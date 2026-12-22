# Market data sources

Rule: only authorised APIs or files the user is entitled to. No scraping, no bypassing logins.

| Market | Source in app | Status | Notes |
|---|---|---|---|
| NEPSE | CSV import | Working; source file provenance supplied by importer label | No free official public API identified. Export history from your broker/TMS or another source whose terms permit your use. |
| NSE/BSE | CSV import | Working; source file provenance supplied by importer label | NSE/BSE offer no free programmatic API; licensed feeds are paid. Daily bhavcopy files you download can be converted to the CSV format. |
| US | Alpha Vantage (free key) | Adapter + refresh tested with mocked responses, **unverified live** | Free tier limits may change. Set `ALPHA_VANTAGE_API_KEY`; refresh from Settings or schedule `scripts/refresh_eod.py`. |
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
`total traded quantity`. Thousands separators are removed. Exact duplicate rows are collapsed.
Conflicting rows for the same symbol and session date are rejected; the importer no longer silently
keeps the last row. Invalid/missing dates, non-numeric OHLC values, and invalid volume values are
also rejected rather than silently discarded. Re-importing accepted data updates existing dates
instead of duplicating them.

## Bulk files (many symbols)
**Markets → Bulk import** or `POST /api/import/bulk`. Layout is auto-detected:

| Layout | Expected headers | Notes |
|---|---|---|
| nse_udiff | TckrSymb, SctySrs, OpnPric, HghPric, LwPric, ClsPric, TtlTradgVol, TradDt | Current NSE CM bhavcopy; EQ/BE only |
| nse_legacy | SYMBOL, SERIES, OPEN, HIGH, LOW, CLOSE, TOTTRDQTY, TIMESTAMP | Older NSE bhavcopy; EQ/BE only |
| nepse_price | Symbol, Business Date, Open Price, High Price, Low Price, Close Price, Total Traded Quantity | Column names differ between NEPSE sources; tested only with a constructed sample |
| generic | symbol, date, open, high, low, close, volume | Always works |

BSE bhavcopy files do not include the date in every row, so convert them to *generic* first.

## Fundamentals
**Markets → Fundamentals import**: `symbol` plus any of `pe_ratio, pb_ratio, market_cap, sector, name`.
You must name the source; it is stored with the instrument and shown in signals.

## Data quality checks (`app/services/market_data/quality.py`)
Fail: duplicate dates, high/low inconsistent with open/close, non-positive prices, missing OHLC,
fewer than 60 bars. Warn: <90% of expected trading days, >40% single-day moves (possible
splits/bonus shares), many zero-volume days, stale data. Signals are withheld on *fail* or *stale*.

## Time zones and holidays
Each market has its exchange time zone and effective trading weekdays. NEPSE traded Sunday–Thursday through 2026-04-05 and moved to Monday–Friday from 2026-04-06. The change is supported by contemporaneous reporting of NEPSE's board decision; keep this effective date under review against official exchange notices/session records.
Exchange holidays change yearly and are **not bundled**. Import the exchange's official list on
**Markets → Holiday calendar** (`date,description` CSV, see `data/calendars/README.md`). Imported
holidays are used by market-open status, data coverage checks and the demo simulator.

## Corporate actions
Record splits and bonus issues on **Markets → Corporate actions**. Prices before the ex-date are
divided by the factor and volumes multiplied (10% bonus → 1.10, 2-for-1 split → 2) whenever data
is loaded for indicators, signals, charts and backtests. Stored raw prices are never changed.
Rights issues and cash dividends are not adjusted yet. If you import already-adjusted prices,
do not also record the action. The >40% move warning flags likely missing actions.

## Provenance limitation
The current price-bar schema stores a human-readable source label, data status, and ingestion
timestamp. It does **not yet store the original file hash or physical row number**, so those
details cannot currently be audited per imported bar. Treat user-provided source labels as
descriptive metadata, not independent verification of authenticity or licensing. File-hash and
row-level import-batch provenance remain a follow-up item in this phase.
