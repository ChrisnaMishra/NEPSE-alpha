# Project status

_Last updated: 2026-12-17 (session 2: Phase 2)_

Private GitHub repo: https://github.com/ChrisnaMishra/ai-trading-intelligence-hub
CI (GitHub Actions) runs on every push: backend on SQLite, backend on **PostgreSQL**
(migrations up/down + full test suite), frontend typecheck/tests/build, dependency audits.

## Completed and tested
| Module | Evidence |
|---|---|
| Backend app, config, health/readiness | `tests/test_api.py::test_health` |
| Login, sessions, CSRF, lockout | `tests/test_auth.py`; browser sign-in/sign-out checked |
| DB models + Alembic migrations 0001-0002 | `tests/test_migrations.py`; CI PostgreSQL job |
| CSV import, dedupe, re-import upsert | `tests/test_api.py`, `test_signals_quality.py` |
| Bulk import (generic, NSE UDiFF/legacy detection, EQ filter) | `tests/test_phase2.py` |
| Fundamentals import → fundamental score / scanner | `test_fundamentals_import_feeds_signal` (hand-checked score 80) |
| Holiday calendars | `test_holiday_import_affects_calendar` |
| Split/bonus adjustment | `test_adjustment_hand_example`, `test_bonus_factor_and_stacking`, API test; browser checked |
| Relative strength vs index | `test_relative_strength_vs_index` (hand-checked +10%) |
| Alpha Vantage parsing + refresh + quota stop | mocked HTTP tests |
| Data quality checks, NEPSE Sun-Thu calendar | `tests/test_signals_quality.py` |
| Indicators (hand-calculated) | `tests/test_indicators.py` |
| Fee models, position sizing, drawdown | `tests/test_fees_risk.py` |
| Signal engine + data gate | `tests/test_signals_quality.py` |
| Scanner, analyst team, assistant | `tests/test_api.py` |
| Backtester (hand example, costs, no look-ahead) | `tests/test_backtest.py` |
| Paper trading (fees, P/L, lot, stale, no shorting) | `tests/test_api.py` |
| Portfolio valuation + risk, watchlist | `tests/test_api.py` |
| Frontend typecheck, unit tests, production build | `tsc -b`, `vitest`, `vite build` |
| Dependency audit | `pip-audit` and `npm audit` clean at last run |

Totals: **60 backend tests passed, 0 failed (SQLite locally, PostgreSQL in CI); 2 frontend tests passed.**

## Not done / known limitations
* docker-compose stack not run end to end (Docker not installed locally).
* Alpha Vantage not verified live (no API key).
* NEPSE / NSE bulk layouts tested with constructed samples, not real downloaded files.
* No ML model; no Qlib/FinRL/TradingAgents (see docs/AI_MODELS.md).
* No live/delayed data for any market.
* Rights issues and dividends not adjusted; NEPSE capital gains tax not applied.
* Single user only; no password-change UI; no audit log.
* Reports page is a placeholder.
* Fee schedules are defaults to verify against current broker rates.

## Credentials / access needed
* Optional: free Alpha Vantage key (`ALPHA_VANTAGE_API_KEY`).
* Real historical CSVs / bhavcopy files for NEPSE, NSE, BSE and index data.
* Docker Desktop, if you want the containerised stack.

## Next tasks
Phase 2 leftovers, then Phase 3 (quant and ML). See docs/DEVELOPMENT_ROADMAP.md.
