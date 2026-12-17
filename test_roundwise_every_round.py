import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import roundwise_every_round as runner


class RoundwiseRunnerTests(unittest.TestCase):
    def test_next_run_uses_five_minutes_after_each_quarter(self):
        ct = ZoneInfo("America/Chicago")
        now = datetime(2026, 12, 17, 12, 6, tzinfo=ct)
        self.assertEqual(runner.next_run(now), datetime(2026, 12, 17, 12, 20, tzinfo=ct))

    def test_report_uses_fixed_515_start_and_latest_first(self):
        latest = runner.FIXED_START + 900
        rows = []
        for epoch, outcome in ((latest, "UP"), (runner.FIXED_START, "DOWN")):
            rows.append(
                {
                    "t": epoch,
                    "a": "BTC",
                    "reason": "",
                    "net": 9.5 if outcome == "UP" else -20.5,
                    "o": outcome,
                    "u": 0.40,
                    "v": 0.61,
                    "d": "UP",
                    "q": 61,
                    "fee": 0.6,
                    "cost": 24.4,
                    "pay": 61 if outcome == "UP" else 0,
                }
            )
        report = runner.build_report({"latest": latest, "rows": rows}, {"trades": []})
        self.assertIn("Since 5:15 PM CT: 1W–1L", report)
        self.assertIn("SIMULATED PAPER REPLAY", report)
        self.assertIn("Batch:", report)


if __name__ == "__main__":
    unittest.main()
