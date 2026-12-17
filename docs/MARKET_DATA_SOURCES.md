# Market data sources

Rule: only authorised APIs or files the user is entitled to. No scraping, no bypassing logins.

| Market | Source in app | Status | Notes |
|---|---|---|---|
| NEPSE | CSV import | Working | No free official public API identified. Export history from your broker/TMS or another source whose terms permit your use. |
| NSE/BSE | CSV import | Working | NSE/BSE offer no free programmatic API; licensed feeds are paid. Daily bhavcopy files you download can be converted to the CSV format. Broker APIs (e.g. Kite Connect) are paid and would need an adapter. |
| US | Alpha Vantage (free key) | Adapter written, **unverified live** | Free tier has a low daily quota. Set `ALPHA_VANTAGE_API_KEY`. |
| US | CSV import | Working | |
| Any | Local simulator | Working | Demo/test only. Stored as `simulated`, `DEMO-*` symbols. |

**yfinance is intentionally not used:** it relies on unofficial Yahoo endpoints whose terms do not
permit this use.

## CSV format
```
date,open,high,low,close,volume
2024-01-02,100.00,101.50,99.20,101.10,125000
```
Accepted aliases: `timestamp`, `ltp`, `closing price`, `open price`, `high price`, `low price`,
`total traded quantity`. Thousands separators are removed. Duplicate dates keep the last row.
Re-importing the same symbol updates existing dates instead of duplicating them.

## Data quality checks (`app/services/market_data/quality.py`)
Fail: duplicate dates, high/low inconsistent with open/close, non-positive prices, missing OHLC,
fewer than 60 bars. Warn: <90% of expected trading days, >40% single-day moves (possible
splits/bonus shares), many zero-volume days, stale data. Signals are withheld on *fail* or *stale*.

## Time zones and holidays
Each market has its exchange time zone and trading weekdays (NEPSE trades Sunday-Thursday).
Exchange holidays change yearly and are **not bundled**; register them with
`app.core.markets.register_holidays()` (a CSV loader is on the roadmap). Until then the UI notes
that holidays are ignored.

## Corporate actions
Not handled yet. Import **adjusted** prices where possible; the >40% move warning flags likely
unadjusted splits/bonus issues.
