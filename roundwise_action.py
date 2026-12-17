#!/usr/bin/env python3
"""Run one scheduled Roundwise refresh and require ntfy delivery."""

import roundwise_service as service


def main() -> int:
    ok, message = service.run_round("github-actions")
    print(message, flush=True)
    state = service.state_snapshot()
    if state.get("last_notification_error"):
        return 1
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
