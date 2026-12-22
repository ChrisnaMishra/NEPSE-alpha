# NEPSE Alpha

Multi-market (NEPSE · NSE/BSE · NYSE/NASDAQ) market analysis, screening, signals,
backtesting, **paper trading** and portfolio tracking.

**[Try the live demo](https://nepse-alpha-demo.onrender.com)**: view only, no sign-up, made-up stocks. It sleeps when nobody
is using it, so the first visit can take about a minute.

> **Real-money execution is disabled by design.** No broker integration exists. Everything
> here is for education and research, not investment advice.

## What works today (v0.4)

| Area | Status |
|---|---|
| FastAPI backend + health checks (`/api/health`, `/api/health/ready`) | Working |
| Login (scrypt hashes, HttpOnly session cookie, CSRF header, lockout) | Working |
| SQLite (default) / PostgreSQL + Alembic migrations | Working; PostgreSQL tested in CI |
| CSV import for any market, with dedupe and data-quality checks | Working |
| Bulk import: NSE bhavcopy (UDiFF + legacy), NEPSE price export, generic multi-symbol | Working (real exchange files not yet tried) |
| Fundamentals CSV import, holiday calendars, split/bonus adjustment | Working |
| Relative strength vs the market index in the scanner | Working (needs index CSV) |
| Alpha Vantage adapter (US) + EOD refresh | Tested with mocked responses; **not verified live** (no key) |
| Indicators: SMA, EMA, RSI, MACD, Bollinger, ATR, volatility | Working, tested against hand calculations |
| Stock scanner (price, change, volume, RSI, MACD, MAs, RS, trend, volatility, P/E, market cap) | Working |
| Signal engine (entry/stop/targets/R:R/scores/invalidations, data-quality gate) | Working (rules decide; approved ML model sets confidence) |
| ML Lab: walk-forward training, baselines, promotion gate, calibration | Working; nothing approved on simulated demo data (by design) |
| 7-role analyst team (deterministic, final analyst applies vetoes) | Working |
| Backtester with NEPSE/India/US fee models, slippage, next-bar fills | Working, single stock and multi-stock portfolio |
| Paper trading with simulated fills and stale-price guard | Working |
| Portfolio tracking, sector exposure, volatility, VaR | Working |
| List of all NEPSE-listed companies and mutual funds, with search and sectors (names only, no prices) | Working |
| Import my shares from MeroShare (My Shares + My WACC) or a pasted holdings table | Working |
| Local research assistant (answers only from stored data) | Working |
| Signal track record (recorded + backfilled, outcomes, hit rate by confidence) | Working |
| Alerts (price, RSI, daily move, BUY/SELL signal), checked after each import | Working; in-app and browser pop-ups |
| Owner control of logins (add, block, new password) | Working |
| NEPSE broker choice with a link to the broker's own TMS page | Working; no TMS password is asked for |
| Daily report per market (screen + printable/PDF), CSV exports | Working |
| `scripts/daily_run.py` end-of-day job for Task Scheduler | Working |
| React dashboard (13 sections + Alerts), phone layout | Working |
| Live/delayed data feeds, LLM provider, email/SMS alerts, Qlib/FinRL | **Not built**, see `docs/DEVELOPMENT_ROADMAP.md` |

Full status: [PROJECT_STATUS.md](PROJECT_STATUS.md).

## Help build NEPSE Alpha

Developers, testers and people who know the Nepali market are all welcome. Start with the
[help wanted](https://github.com/ChrisnaMishra/NEPSE-alpha/labels/help%20wanted) and
[good first issue](https://github.com/ChrisnaMishra/NEPSE-alpha/labels/good%20first%20issue) lists,
then read [CONTRIBUTING.md](CONTRIBUTING.md). Real-money trading is out of scope.

## Quick start (Windows PowerShell, no Docker needed)

Prerequisites: Python 3.11+ and Node.js 20+.

```powershell
# 1. Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
alembic upgrade head                      # create/upgrade the database
python ..\scripts\create_user.py yourname   # one-time: create your login (asks for a password)
python ..\scripts\seed_demo.py            # optional: SIMULATED demo data (DEMO-* symbols)
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
# 2. Frontend (second terminal)
cd apps\web
npm install
npm run dev
```

Open http://127.0.0.1:5173 and sign in. The API docs are at http://127.0.0.1:8000/docs.

macOS/Linux: use `source .venv/bin/activate` and `python ../scripts/seed_demo.py`.

## Tests

```powershell
cd backend; pytest -q; ruff check app tests
cd ..\apps\web; npx tsc -b; npx vitest run
```

## Using real data

No free, authorised live API exists for NEPSE or NSE/BSE, so the app imports CSV files.
Go to **Markets → Import CSV** and upload a file with `date,open,high,low,close,volume`
columns (see `data/samples/sample_ohlcv.csv`), or use **Bulk import** for a daily NSE bhavcopy
or a NEPSE price export that holds many symbols. Index data (NEPSE, NIFTY 50, SENSEX,
S&P 500, NASDAQ) is imported the same way with the *Index* option.
See [docs/MARKET_DATA_SOURCES.md](docs/MARKET_DATA_SOURCES.md).

## Documentation

[Installation](docs/INSTALLATION.md) · [Public demo](docs/PUBLIC_DEMO.md) · [Architecture](docs/ARCHITECTURE.md) ·
[API](docs/API_DOCUMENTATION.md) · [Data sources](docs/MARKET_DATA_SOURCES.md) ·
[AI models](docs/AI_MODELS.md) · [Backtesting](docs/BACKTESTING_GUIDE.md) ·
[Paper trading](docs/PAPER_TRADING_GUIDE.md) · [Security](docs/SECURITY.md) ·
[Troubleshooting](docs/TROUBLESHOOTING.md) · [Roadmap](docs/DEVELOPMENT_ROADMAP.md) ·
[Contributing](CONTRIBUTING.md)

## Licence

[MIT](LICENSE)
