# Development roadmap

Owner: Project Manager role. Items move to PROJECT_STATUS.md when done and tested.

## Phase 1: Foundation (this session) ✅
Backend, DB + migrations, CSV/simulated/Alpha Vantage providers, data quality, indicators,
scanner, rule-based signals, analyst team, backtester, paper trading, portfolio, local assistant,
React dashboard, tests, CI, Docker files, docs.

## Phase 2: Real data and safety (next)
1. Run the Postgres/docker-compose path end to end and add it to CI as a service.
2. Authentication: local single-user login (argon2 password hash, HTTP-only session cookie), CSRF.
3. Holiday calendar CSV loader per exchange; corporate-action (split/bonus) adjustment.
4. Verify Alpha Vantage live with a free key; scheduled EOD refresh job.
5. Bulk CSV import (a folder of files / NEPSE floorsheet / NSE bhavcopy converter).
6. Fundamentals import (CSV) feeding the fundamental score.
7. Benchmark-relative strength using imported index data.

## Phase 3: Quant and ML
1. Feature store from stored bars; walk-forward split utility with purge/embargo.
2. scikit-learn / XGBoost classifier for 5-day forward return sign; compare vs rule baseline.
3. Calibration report; ML feeds `model_confidence` only if it beats the baseline out of sample.
4. Evaluate Qlib on a clean US dataset (Python-version compatibility check first).
5. Portfolio-level backtests (multiple symbols, position sizing from Risk module).

## Phase 4: Product
Reports (daily summary, signal log, PDF/CSV export), alerts, signal history tracking,
optional LLM provider (only with owner approval for API costs), mobile layout polish.

## Out of scope until explicitly approved
Real-money order execution of any kind.
