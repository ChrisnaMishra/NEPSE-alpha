# Architecture

Owner: CTO role. Reviewed by: Security, Risk, QA roles.

## Goals that drive the design

1. **No fabricated data.** Every price the system shows carries a `data_status`
   (`live`, `delayed`, `historical`, `cached`, `simulated`, `imported`) and a source + timestamp.
2. **No real-money execution.** There is no broker execution module. Paper trading only.
   `REAL_TRADING_ENABLED` is hard-coded to `False` in `app/core/config.py` and is checked by a test.
3. **Works offline, free, on one laptop.** SQLite by default, PostgreSQL optional via Docker.
   No paid API is required. AI/LLM providers are optional plug-ins; every essential
   calculation has a deterministic local implementation.
4. **Swappable providers.** Market data, LLM, and fee models sit behind small interfaces.

## High-level layout

```
apps/web/ (React + TS + Vite + Tailwind + lightweight-charts)
    |  HTTP/JSON (Vite dev proxy /api -> :8000)
backend/app/
    api/            FastAPI routers (thin: validate, call service, serialise)
    core/           config, logging, market definitions, fee models
    database/       SQLAlchemy engine/session, Base
    models/         ORM tables
    schemas/        Pydantic request/response models
    services/
        market_data/    provider interface, CSV + simulated + Alpha Vantage adapters,
                        storage (upsert/dedupe), data-quality checks, exchange calendars
        analytics/
          indicators/   SMA, EMA, RSI(Wilder), MACD, Bollinger, ATR, volatility
          signals/      rule-based multi-factor signal engine with data-quality gate
          ml/           causal features, walk-forward splits (purge gap), training vs
                        baselines, promotion gate, hash-verified model serving
          backtesting/  single-stock and multi-stock portfolio engines, next-bar fills, costs, metrics
          reports/      daily market report, printable HTML, CSV (formula-safe)
        ai_assistant/   7-role analyst workflow (deterministic) + optional LLM provider
        risk_engine/    position sizing, stop/target, portfolio risk metrics
        paper_trading/  virtual account, orders, fills, stale-price guard
        portfolio/      holdings, valuation, exposure
        tracking/       signal history + outcome evaluation, alert rules/evaluation
    alembic/        migrations
infrastructure/ docker-compose stack
quant/          research notebooks/strategies/models live here (not imported by the app)
data/imports    user CSV drops; data/samples sample CSV format
```

## Request flow example: generate a signal

1. `GET /api/signals/{market}/{symbol}`
2. Router loads bars from `price_bars` via `market_data.storage`.
3. `market_data.quality.assess()` returns a quality report. If status is `fail`, the
   engine returns `NO_SIGNAL` with the reasons. No signal is ever generated from bad data.
4. `analytics.indicators` compute features using only bars up to and including the signal bar.
5. `analytics.signals.engine` scores technical / trend / volume / (fundamental if available),
   derives entry zone, ATR stop, targets, R:R, and invalidation conditions.
6. Response carries `data_status` of the underlying bars (e.g. `simulated`).

## Data status rules

| Status      | Meaning                                                     |
|-------------|-------------------------------------------------------------|
| live        | Real-time from an authorised feed (none configured yet)     |
| delayed     | Exchange-delayed quotes from an authorised feed             |
| historical  | End-of-day history from an authorised provider              |
| imported    | Loaded by the user from a CSV file; provenance is the user's |
| cached      | Previously fetched, re-served from DB                       |
| simulated   | Synthetic data generated locally for demos and tests       |

The UI renders a coloured badge for every status. Simulated data uses obviously
fake symbols (`DEMO-*`) so it can never be mistaken for a real instrument.

## Look-ahead and leakage controls

* Indicators are causal (rolling/ewm only, no centred windows, no `shift(-n)` in features).
* Backtester decides on bar *t* close and fills at bar *t+1* open, plus slippage.
* Signal engine evaluates only on the last available bar.
* ML features use only bars <= t (tested); labels use `shift(-h)` and exist only in the label column.
* Walk-forward folds are split by date. The `h` dates before each test block are purged from training (tested).
* A model reaches signals only after passing the out-of-sample promotion gate; simulated data is never approved.

## Technology decisions log

| Decision | Reason |
|---|---|
| SQLite default, Postgres optional | Zero-install local dev; Postgres via docker-compose. Docker is not installed on the dev machine yet. |
| Indicators in pandas, not TA-Lib | TA-Lib needs a C library and has no reliable wheels for Python 3.15. Our implementations are tested against hand-computed values. |
| Custom backtester first, Backtesting.py later | Backtesting.py is AGPL-3.0: fine for private use but restricts distribution. Custom engine gives market-specific costs and is fully tested. |
| scikit-learn for ML; XGBoost optional | BSD / Apache-2.0, wheels for Python 3.12 and 3.15. XGBoost is only used if installed. |
| Qlib / FinRL / TradingAgents deferred | Heavy dependencies, Python-version constraints (pyqlib has no Python 3.15 wheel, checked 2026-12-17), and they need real data first. See DEVELOPMENT_ROADMAP.md. |
| No yfinance / NSE-site scraping | Not an authorised API; violates provider terms. CSV import + Alpha Vantage (free key) instead. |
| Rule-based analyst agents | Claude Pro has no API access. Agents are deterministic; an `LLMProvider` interface allows adding Anthropic API later if the owner chooses to pay. |
