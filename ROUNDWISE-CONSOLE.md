# ROUNDWISE / KALSHI EDITION

**Research operations console** · Version 1.0

> **Current operating state: PAUSED — live integration not verified.**
> The offline validation workflow passed. This is a control panel, not a live quote terminal.

## Operations

| System | State |
|:---|:---|
| Cloud execution | Available |
| Offline validation | Passed |
| Live market-data collection | Not enabled |
| Continuous learning | Not enabled |
| Real-money execution | Disabled |

[**View latest verified test report**](../../actions/runs/51819553051) · [All workflow activity](../../actions) · [Validation source](kalshi_research_audit.py)

## Research coverage

| Asset | Quote feed | Verified observations |
|:---|:---|---:|
| BTC — Bitcoin | Not connected | 0 |
| SOL — Solana | Not connected | 0 |
| ETH — Ethereum | Not connected | 0 |
| XRP — XRP | Not connected | 0 |
| DOGE — Dogecoin | Not connected | 0 |

The zero counts refer to this new Kalshi integration, not prior archived studies. No simulated performance is reported without verified observations.

## Data integrity

The offline test suite checks source identity, historical checkpoint timestamps, finalized settlement, bid/ask consistency, duplicate rejection, and probability calibration calculations. It uses synthetic test data.

## Operating requirements

- Verified crypto-specific market data and settlement access.
- Appropriate data-use permission before continuous collection or storage.
- End-to-end validation of timestamp accuracy and data completeness.

Public documentation: [Kalshi market data](https://docs.kalshi.com/getting_started/quick_start_market_data).

---

*Status snapshot: December 25, 2026. Workflow activity links show actual execution history. No orders, credentials, private account data, or historical market records are exposed here.*
