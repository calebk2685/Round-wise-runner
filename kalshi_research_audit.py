"""Roundwise: Kalshi-only completed-round data validator (offline, read-only).
No network access, account credentials, order execution, or live predictions.
Input is an authorized Kalshi export normalized into the documented fields below.
The minute-nine candle is a historical minute close, not a guaranteed fill.
"""
from decimal import Decimal, InvalidOperation
import csv
import json
import sys

ASSETS = ("BTC", "SOL", "ETH", "XRP", "DOGE")
FIELDS = ("source", "asset", "ticker", "round_end_ts", "end_period_ts",
          "yes_bid_close_dollars", "yes_ask_close_dollars", "result", "market_status")

def probability(value):
    p = Decimal(str(value))
    if not p.is_finite() or not Decimal("0") < p < Decimal("1"):
        raise ValueError("missing or invalid quote")
    return p

def audit(row):
    if row.get("source") != "kalshi" or row.get("asset") not in ASSETS:
        raise ValueError("unexpected source or asset")
    if not row.get("ticker") or not row["ticker"].startswith("KX"+row["asset"]+"15M-"):
        raise ValueError("unexpected series ticker")
    if int(row["end_period_ts"]) != int(row["round_end_ts"]) - 360:
        raise ValueError("incorrect minute-nine checkpoint")
    if row.get("market_status") != "finalized" or row.get("result") not in ("yes", "no"):
        raise ValueError("settlement not finalized")
    bid = probability(row["yes_bid_close_dollars"])
    ask = probability(row["yes_ask_close_dollars"])
    if bid > ask:
        raise ValueError("crossed quote")
    midpoint = (bid + ask) / 2
    outcome = Decimal(int(row["result"] == "yes"))
    return (midpoint - outcome)**2

def report(rows):
    stats = {a: {"valid": 0, "skipped": 0, "sum_brier": Decimal(0)} for a in ASSETS}
    seen = set()
    for row in rows:
        a = row.get("asset")
        if a not in stats:
            continue
        try:
            key = (a, row["ticker"])
            if key in seen:
                raise ValueError("duplicate")
            score = audit(row)
            seen.add(key)
            stats[a]["valid"] += 1
            stats[a]["sum_brier"] += score
        except (KeyError, ValueError, TypeError, InvalidOperation):
            stats[a]["skipped"] += 1
    return {a: {"valid": s["valid"], "skipped": s["skipped"],
                "brier_score": float(s["sum_brier"]/s["valid"]) if s["valid"] else None}
            for a,s in stats.items()}

def self_test():
    row = dict(zip(FIELDS, ("kalshi","BTC","KXBTC15M-SYNTHETIC",1800,1440,"0.60","0.80","yes","finalized")))
    assert audit(row) == Decimal("0.09")
    assert report([row,row])["BTC"] == {"valid":1,"skipped":1,"brier_score":0.09}
    for bad in (dict(row,source="coinbase"),dict(row,end_period_ts=1439),
                dict(row,market_status="closed"),dict(row,yes_ask_close_dollars="0.20"),
                dict(row,yes_ask_close_dollars="NaN")):
        assert report([bad])["BTC"]["valid"] == 0
    print("Synthetic validator tests passed; no real market data accessed.")

if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--self-test":
        self_test()
    elif len(sys.argv) == 2:
        with open(sys.argv[1], newline="", encoding="utf-8-sig") as f:
            print(json.dumps(report(csv.DictReader(f)), indent=2))
    else:
        raise SystemExit("Provide an authorized completed-round CSV or --self-test.")
