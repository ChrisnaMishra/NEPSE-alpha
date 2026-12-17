# Development roadmap

Owner: Project Manager role. Items move to PROJECT_STATUS.md when done and tested.

## Phase 1: Foundation (this session) ✅
Backend, DB + migrations, CSV/simulated/Alpha Vantage providers, data quality, indicators,
scanner, rule-based signals, analyst team, backtester, paper trading, portfolio, local assistant,
React dashboard, tests, CI, Docker files, docs.

## Phase 2: Real data and safety ✅ (session 2)
1. ✅ PostgreSQL migrations + full test suite in CI. ⏳ docker-compose itself not yet run (no Docker).
2. ✅ Single-user login (scrypt, HttpOnly session cookie, CSRF header, lockout).
3. ✅ Holiday calendar CSV import; split/bonus price adjustment. ⏳ Rights issues, dividends.
4. ✅ Alpha Vantage refresh service, UI and schedulable script. ⏳ Live verification needs a key.
5. ✅ Bulk import: NSE bhavcopy (UDiFF, legacy), NEPSE price export, generic. ⏳ Try with real files.
6. ✅ Fundamentals CSV import feeding fundamental score and scanner.
7. ✅ Relative strength vs the market's primary index in the scanner.

### Phase 2 leftovers
* Run `docker compose up` end to end once Docker is installed.
* Verify NEPSE/NSE layouts against real downloaded files; adjust column aliases.
* Password change endpoint/UI; audit log of logins and paper orders.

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
