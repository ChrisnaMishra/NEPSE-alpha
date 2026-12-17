# Project status

_Last updated: 2026-12-17 (session 1)_

## Repository
No existing trading-hub repository was found on the connected GitHub account (it holds
website/game repos only). The project was created from scratch as a local git repository.
**Not pushed to GitHub yet.** Creating a private repo needs owner approval.

## Completed and tested
| Module | Evidence |
|---|---|
| Backend app, config, health/readiness | `tests/test_api.py::test_health` |
| DB models + Alembic migration 0001 | `tests/test_migrations.py` (upgrade/downgrade on SQLite) |
| CSV import, dedupe, re-import upsert | `test_import_and_reimport_no_duplicates`, `test_normalise_dedupes_and_sorts` |
| Data quality checks | `test_quality_detects_bad_rows` |
| NEPSE Sun-Thu calendar | `test_nepse_calendar_sunday_to_thursday` |
| Indicators (hand-calculated) | `tests/test_indicators.py` (SMA, EMA, RSI, MACD, Bollinger, ATR, causality) |
| Fee models (hand-calculated) | `tests/test_fees_risk.py` |
| Position sizing, max drawdown | `tests/test_fees_risk.py` |
| Signal engine + data gate | `tests/test_signals_quality.py` |
| Scanner, analyst team, assistant | `tests/test_api.py` |
| Backtester (hand example, costs, no look-ahead) | `tests/test_backtest.py` |
| Paper trading (fees, P/L, lot, stale, no shorting) | `tests/test_api.py` |
| Portfolio valuation + risk, watchlist | `tests/test_api.py` |
| Frontend typecheck, unit tests, production build | `tsc -b`, `vitest`, `vite build` |
| Dashboard in browser | Manually verified: overview, paper order, backtest, chart; no console errors |
| Dependency audit | `pip-audit`: none found; `npm audit`: 0 vulnerabilities |

Totals: **40 backend tests passed, 0 failed; 2 frontend tests passed.**

## Not done / known limitations
* Authentication: not implemented (localhost-only use until Phase 2).
* PostgreSQL + docker-compose: files written, **not run** (Docker not installed on dev machine).
* GitHub Actions CI: written, **not run** (repo not pushed).
* Alpha Vantage adapter: **not verified live** (no API key).
* No ML model, no Qlib/FinRL/TradingAgents integration (see docs/AI_MODELS.md).
* No live/delayed data for any market; NEPSE and NSE/BSE rely on CSV import.
* Holiday calendars and corporate-action adjustment: not implemented.
* NEPSE capital gains tax not applied in P/L.
* Reports page is a placeholder.
* Fee schedules are configurable defaults and must be verified against current broker rates.

## Credentials / access needed
* Approval to create and push a **private GitHub repo** (account has `gh` access).
* Optional: free Alpha Vantage key (`ALPHA_VANTAGE_API_KEY`).
* Real historical CSVs for NEPSE / NSE / BSE (and index CSVs).
* Docker Desktop installed, if you want the PostgreSQL stack.

## Next tasks
See docs/DEVELOPMENT_ROADMAP.md, Phase 2.
