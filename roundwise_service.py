#!/usr/bin/env python3
"""Always-on HTTP service for the private Roundwise paper-replay refresher.

The service runs the existing refresh at :05, :20, :35, and :50 Central,
sends the resulting report to ntfy, and exposes a small health page. It does
not place trades or connect to a brokerage.
"""

from __future__ import annotations

import hmac
import html
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import roundwise_every_round as runner


STATE_LOCK = threading.Lock()
RUN_LOCK = threading.Lock()
STOP_EVENT = threading.Event()
STATE: dict[str, Any] = {
    "started_at_ct": datetime.now(runner.CT).isoformat(timespec="seconds"),
    "next_run_ct": None,
    "running": False,
    "last_trigger": None,
    "last_attempt_ct": None,
    "last_success_ct": None,
    "last_run_ok": None,
    "last_error": None,
    "last_notification_error": None,
}


def update_state(**values: Any) -> None:
    with STATE_LOCK:
        STATE.update(values)


def state_snapshot() -> dict[str, Any]:
    with STATE_LOCK:
        result = dict(STATE)
    result["roundwise_configured"] = bool(os.environ.get("ROUNDWISE_SITE_TOKEN"))
    result["ntfy_configured"] = bool(os.environ.get("NTFY_TOPIC"))
    return result


def redacted_error(exc: BaseException) -> str:
    message = str(exc) or exc.__class__.__name__
    for secret_name in ("ROUNDWISE_SITE_TOKEN", "NTFY_ACCESS_TOKEN", "ROUNDWISE_RUN_KEY"):
        secret = os.environ.get(secret_name)
        if secret:
            message = message.replace(secret, "[redacted]")
    return message[-800:]


def send_ntfy(title: str, message: str, *, priority: str = "default", tags: str = "chart_with_upwards_trend") -> None:
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic:
        raise RuntimeError("NTFY_TOPIC is not configured")

    server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").strip().rstrip("/")
    parsed = urllib.parse.urlparse(server)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise RuntimeError("NTFY_SERVER must be a valid http or https URL")

    url = server + "/" + urllib.parse.quote(topic, safe="")
    headers = {
        "Content-Type": "text/plain; charset=utf-8",
        "User-Agent": "RoundwisePhoneCloudRunner/1.0",
        "X-Title": title,
        "X-Priority": priority,
        "X-Tags": tags,
    }
    access_token = os.environ.get("NTFY_ACCESS_TOKEN", "").strip()
    if access_token:
        headers["Authorization"] = "Bearer " + access_token

    request = urllib.request.Request(url, data=message.encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            if response.status < 200 or response.status >= 300:
                raise RuntimeError(f"ntfy returned HTTP {response.status}")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"ntfy returned HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"ntfy request failed: {exc.reason}") from exc


def run_round(trigger: str) -> tuple[bool, str]:
    if not RUN_LOCK.acquire(blocking=False):
        return False, "A Roundwise refresh is already running"

    try:
        update_state(
            running=True,
            last_trigger=trigger,
            last_attempt_ct=datetime.now(runner.CT).isoformat(timespec="seconds"),
            last_error=None,
            last_notification_error=None,
        )
        token = os.environ.get("ROUNDWISE_SITE_TOKEN", "").strip()
        if not token:
            raise RuntimeError("ROUNDWISE_SITE_TOKEN is not configured")

        last_error: Exception | None = None
        report = ""
        for attempt in range(1, 4):
            try:
                report = runner.run_once(token, notify=False)
                last_error = None
                break
            except Exception as exc:  # retry transient Site or public-data failures
                last_error = exc
                if attempt < 3:
                    STOP_EVENT.wait(5 * attempt)
        if last_error is not None:
            raise last_error

        notification_error = None
        try:
            send_ntfy("Roundwise | Paper replay", report)
        except Exception as exc:
            notification_error = redacted_error(exc)

        update_state(
            last_success_ct=datetime.now(runner.CT).isoformat(timespec="seconds"),
            last_run_ok=True,
            last_error=None,
            last_notification_error=notification_error,
        )
        if notification_error:
            return True, "Refresh succeeded, but ntfy failed: " + notification_error
        return True, "Refresh and ntfy notification succeeded"
    except Exception as exc:
        message = redacted_error(exc)
        update_state(last_run_ok=False, last_error=message)
        try:
            send_ntfy(
                "Roundwise refresh failed",
                f"{datetime.now(runner.CT).strftime('%b %d, %Y %I:%M:%S %p CT')}\n{message}",
                priority="high",
                tags="warning",
            )
        except Exception as notify_exc:
            update_state(last_notification_error=redacted_error(notify_exc))
        return False, message
    finally:
        update_state(running=False)
        RUN_LOCK.release()


def scheduler_loop() -> None:
    if os.environ.get("ROUNDWISE_RUN_ON_STARTUP", "").strip().lower() in {"1", "true", "yes"}:
        run_round("startup")

    while not STOP_EVENT.is_set():
        try:
            target = runner.next_run(datetime.now(runner.CT))
            update_state(next_run_ct=target.isoformat(timespec="seconds"))
            delay = max(0.0, (target - datetime.now(runner.CT)).total_seconds())
            if STOP_EVENT.wait(delay):
                return
            run_round("scheduled")
        except Exception as exc:
            update_state(last_run_ok=False, last_error=redacted_error(exc))
            if STOP_EVENT.wait(15):
                return


def public_status() -> dict[str, Any]:
    state = state_snapshot()
    return {
        "service": "Roundwise phone cloud runner",
        "alive": True,
        "now_ct": datetime.now(runner.CT).isoformat(timespec="seconds"),
        "roundwise_configured": state["roundwise_configured"],
        "ntfy_configured": state["ntfy_configured"],
        "running": state["running"],
        "next_run_ct": state["next_run_ct"],
        "last_success_ct": state["last_success_ct"],
        "last_run_ok": state["last_run_ok"],
    }


def valid_run_key(headers: Any) -> bool:
    expected = os.environ.get("ROUNDWISE_RUN_KEY", "")
    if not expected:
        return False
    supplied = headers.get("X-Roundwise-Run-Key", "")
    authorization = headers.get("Authorization", "")
    if not supplied and authorization.startswith("Bearer "):
        supplied = authorization[7:]
    return hmac.compare_digest(supplied, expected)


class RoundwiseHandler(BaseHTTPRequestHandler):
    server_version = "RoundwisePhoneCloud/1.0"

    def send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        if self.path.split("?", 1)[0] == "/health":
            self.send_json(200, public_status())
            return
        if self.path.split("?", 1)[0] != "/":
            self.send_json(404, {"error": "Not found"})
            return

        status = public_status()
        next_run = html.escape(str(status["next_run_ct"] or "starting"))
        last_success = html.escape(str(status["last_success_ct"] or "not yet"))
        configured = "yes" if status["roundwise_configured"] and status["ntfy_configured"] else "no"
        running = "yes" if status["running"] else "no"
        body = f"""<!doctype html>
<html lang="en"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="30"><title>Roundwise Runner</title>
<style>body{{font:17px system-ui;background:#0b1020;color:#f5f7ff;margin:0;padding:28px}}
.card{{max-width:520px;margin:auto;background:#151d35;border:1px solid #2b3a63;border-radius:18px;padding:24px}}
h1{{font-size:26px;margin-top:0}}dt{{color:#9eacd1;margin-top:16px}}dd{{margin:4px 0 0;font-weight:650}}</style>
<div class="card"><h1>Roundwise runner is alive</h1><dl>
<dt>Fully configured</dt><dd>{configured}</dd>
<dt>Refresh running now</dt><dd>{running}</dd>
<dt>Next scheduled run</dt><dd>{next_run}</dd>
<dt>Last successful refresh</dt><dd>{last_success}</dd>
</dl><p>This service runs historical simulated paper replays only. It does not place trades.</p></div></html>"""
        encoded = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        if self.path.split("?", 1)[0] != "/run":
            self.send_json(404, {"error": "Not found"})
            return
        if not valid_run_key(self.headers):
            self.send_json(401, {"error": "A valid run key is required"})
            return
        if RUN_LOCK.locked():
            self.send_json(409, {"error": "A refresh is already running"})
            return
        threading.Thread(target=run_round, args=("manual",), daemon=True).start()
        self.send_json(202, {"accepted": True})

    def log_message(self, message_format: str, *args: Any) -> None:
        print(f"HTTP {self.client_address[0]} - {message_format % args}", flush=True)


def main() -> int:
    try:
        port = int(os.environ.get("PORT", "8080"))
    except ValueError:
        print("PORT must be a number", flush=True)
        return 2
    if not 1 <= port <= 65535:
        print("PORT must be between 1 and 65535", flush=True)
        return 2

    scheduler = threading.Thread(target=scheduler_loop, name="roundwise-scheduler", daemon=True)
    scheduler.start()
    server = ThreadingHTTPServer(("0.0.0.0", port), RoundwiseHandler)
    print(f"Roundwise service listening on port {port}", flush=True)
    try:
        server.serve_forever(poll_interval=1)
    except KeyboardInterrupt:
        pass
    finally:
        STOP_EVENT.set()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
