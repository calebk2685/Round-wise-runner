#!/usr/bin/env python3
"""Run the existing Roundwise refresh after every completed 15-minute round.

This wrapper does not place orders and does not generate live directions. It invokes
the Site repository's current refresh.py, then reads the persisted historical replay
and produces a BTC-only report.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


SITE_URL = "https://roundwise-lab.cosmicbuddy4096.chatgpt.site"
FIXED_START = 1_797_462_900  # Dec. 16, 2026 at 5:15 PM America/Chicago
CT = ZoneInfo("America/Chicago")
REPORT_PATH = Path(__file__).with_name("roundwise_latest_report.txt")
RUN_MINUTES = (5, 20, 35, 50)


def private_json(path: str, token: str, attempts: int = 3) -> dict[str, Any]:
    if not path.startswith("/"):
        raise ValueError("Private Site requests must use a relative path")
    request = urllib.request.Request(
        SITE_URL + path,
        headers={
            "Accept": "application/json",
            "OAI-Sites-Authorization": "Bearer " + token,
            "User-Agent": "RoundwiseEveryRound/1.0",
        },
    )
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                return json.load(response)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Private Site read failed after {attempts} attempts: {last_error}")


def current_refresh_path() -> Path:
    configured = os.environ.get("ROUNDWISE_REFRESH_PATH")
    if configured:
        return Path(configured).expanduser().resolve()
    return Path(__file__).with_name("refresh.py")


def run_current_refresh(token: str) -> None:
    refresh_path = current_refresh_path()
    if not refresh_path.is_file():
        raise FileNotFoundError(
            "Current refresh.py was not found. Put this runner beside refresh.py or "
            "set ROUNDWISE_REFRESH_PATH to the repository copy."
        )
    completed = subprocess.run(
        [sys.executable, str(refresh_path)],
        input=token + "\n",
        text=True,
        capture_output=True,
        timeout=300,
        check=False,
        cwd=refresh_path.parent,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "unknown refresh error").strip()
        raise RuntimeError(f"refresh.py failed: {detail[-800:]}")


def dollars(value: float | int | None) -> str:
    return f"${float(value or 0):.2f}"


def signed_dollars(value: float | int | None) -> str:
    number = float(value or 0)
    sign = "+" if number > 0 else "-" if number < 0 else ""
    return f"{sign}${abs(number):.2f}"


def ct_time(epoch: int) -> str:
    value = datetime.fromtimestamp(epoch, CT).strftime("%I:%M %p")
    return value.lstrip("0")


def scored(row: dict[str, Any]) -> bool:
    return (
        row.get("net") is not None
        and not row.get("reason")
        and row.get("d") in {"UP", "DOWN"}
        and row.get("o") in {"UP", "DOWN"}
    )


def build_report(data: dict[str, Any], account: dict[str, Any]) -> str:
    if not isinstance(account, dict) or "trades" not in account:
        raise RuntimeError("The private /account verification read was incomplete")
    latest = int(data["latest"])
    rows = data.get("rows", [])
    by_key = {(int(row["t"]), row["a"]): row for row in rows}
    btc_rows = [
        row
        for row in rows
        if row.get("a") == "BTC"
        and FIXED_START <= int(row.get("t", 0)) <= latest
        and scored(row)
    ]
    wins = sum(row["d"] == row["o"] for row in btc_rows)
    losses = sum(row["d"] != row["o"] for row in btc_rows)
    net = sum(float(row["net"]) for row in btc_rows)

    latest_ct = datetime.fromtimestamp(latest, CT)
    lines = [
        f"SIMULATED PAPER REPLAY • {latest_ct.strftime('%b')} {latest_ct.day}, "
        f"{latest_ct.year} • through {ct_time(latest)} CT",
        f"Since 5:15 PM CT: {wins}W–{losses}L | BTC net {signed_dollars(net)}",
    ]

    batch_spent = 0.0
    batch_payout = 0.0
    batch_net = 0.0
    persisted = 0
    for epoch in (latest, latest - 900, latest - 1800, latest - 2700):
        row = by_key.get((epoch, "BTC"))
        if not row:
            lines.append(f"{ct_time(epoch)} SKIP | persisted BTC row unavailable")
            continue
        persisted += 1
        if not scored(row):
            reason = str(row.get("reason") or "verified BTC data unavailable")
            lines.append(f"{ct_time(epoch)} SKIP | {reason}")
            continue
        direction = row["d"]
        outcome = row["o"]
        mark = "✅" if direction == outcome else "❌"
        quantity = int(row["q"])
        entry = float(row["u"] if direction == "UP" else row["v"])
        spent = float(row["cost"]) + float(row["fee"])
        payout = float(row["pay"])
        result = float(row["net"])
        batch_spent += spent
        batch_payout += payout
        batch_net += result
        lines.append(
            f"{ct_time(epoch)} {mark} {direction} | U {dollars(row['u'])} / "
            f"D {dollars(row['v'])} | {quantity}×{dollars(entry)} | "
            f"spent {dollars(spent)} | settled {outcome} | pay {dollars(payout)} | "
            f"net {signed_dollars(result)}"
        )
    lines.append(
        f"Batch: risk {dollars(batch_spent)} | payout {dollars(batch_payout)} | "
        f"net {signed_dollars(batch_net)}"
    )
    lines.append(
        f"Verified: {persisted}/4 latest BTC rows persisted; /account read succeeded."
    )
    return "\n".join(lines)


def local_notification(report: str) -> None:
    title = "Roundwise | Paper replay"
    summary = "\n".join(report.splitlines()[:3])
    system = platform.system()
    try:
        if system == "Darwin" and shutil.which("osascript"):
            safe_title = title.replace('"', '\\"')
            safe_summary = summary.replace('"', '\\"')
            subprocess.run(
                ["osascript", "-e", f'display notification "{safe_summary}" with title "{safe_title}"'],
                check=False,
                timeout=10,
            )
        elif system == "Linux" and shutil.which("notify-send"):
            subprocess.run(["notify-send", title, summary], check=False, timeout=10)
        elif system == "Windows" and shutil.which("powershell"):
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", f"Write-Host {json.dumps(summary)}"],
                check=False,
                timeout=10,
            )
    except (OSError, subprocess.SubprocessError):
        pass


def run_once(token: str, notify: bool) -> str:
    run_current_refresh(token)
    data = private_json(f"/data?after={FIXED_START}", token)
    account = private_json("/account", token)
    report = build_report(data, account)
    REPORT_PATH.write_text(report + "\n", encoding="utf-8")
    print(report, flush=True)
    if notify:
        local_notification(report)
    return report


def next_run(now: datetime) -> datetime:
    now = now.astimezone(CT)
    for minute in RUN_MINUTES:
        candidate = now.replace(minute=minute, second=0, microsecond=0)
        if candidate > now:
            return candidate
    return (now + timedelta(hours=1)).replace(minute=RUN_MINUTES[0], second=0, microsecond=0)


def run_daemon(token: str, notify: bool) -> None:
    while True:
        target = next_run(datetime.now(CT))
        print(f"Next completed-round refresh: {target.strftime('%b %d, %Y %I:%M %p %Z')}", flush=True)
        while True:
            remaining = (target - datetime.now(CT)).total_seconds()
            if remaining <= 0:
                break
            time.sleep(min(remaining, 30))
        try:
            run_once(token, notify)
        except Exception as exc:  # keep the daemon alive for the following round
            print(f"Roundwise refresh failed: {exc}", file=sys.stderr, flush=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true", help="Refresh and report once now")
    mode.add_argument("--daemon", action="store_true", help="Run at :05, :20, :35 and :50 CT")
    parser.add_argument("--notify", action="store_true", help="Also show a local desktop notification")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    token = os.environ.get("ROUNDWISE_SITE_TOKEN") or getpass.getpass("Private Roundwise service token: ")
    if not token or '"' in token or "\n" in token:
        print("A valid private service token is required.", file=sys.stderr)
        return 2
    try:
        if args.once:
            run_once(token, args.notify)
        else:
            run_daemon(token, args.notify)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"Roundwise runner failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
