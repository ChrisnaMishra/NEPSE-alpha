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
* Run the Docker stack (`infrastructure/docker-compose.yml`) end to end once Docker is installed.
* Verify NEPSE/NSE layouts against real downloaded files; adjust column aliases.
* Password change endpoint/UI; audit log of logins and paper orders.

## Phase 3: Quant and ML (done, session 3)
1. Done: causal feature builder; walk-forward splits with purge gap.
2. Done: logistic / gradient boosting (+ optional XGBoost) vs rule-engine and base-rate baselines.
3. Done: calibration report and promotion gate; only approved models feed `model_confidence`.
4. Done (evaluation only): Qlib has no wheel for Python 3.15, so it is not integrated (see AI_MODELS.md).
5. Done: portfolio-level backtests with equal-weight or ATR risk-based sizing.

Follow-ups: train on real imported history; add a cost-aware target (forward return net of fees);
probability-threshold strategy in the backtester using the walk-forward predictions.

## Phase 4: Product (done, session 4, except the LLM provider)
* Done: signal track record. Record today's signals or backfill past ones (rules only), with outcomes from next-bar open.
* Done: in-app alerts, evaluated after every import, one event per rule per bar.
* Done: daily report per market, on screen and printable (browser Print → PDF); CSV exports.
* Done: `scripts/daily_run.py` for a scheduled end-of-day run.
* Done: phone layout (menu drawer with backdrop, scrollable tables, compact header).
* **Not done, needs owner decision:** optional LLM provider. An Anthropic API key is a paid
  service, separate from a Claude Pro subscription. It will only be added if the owner approves the cost.

## Possible Phase 5
* Email or Telegram delivery of alerts (needs an account/token you provide).
* Cost-aware ML target and a probability-threshold strategy in the backtester.
* Faster backfill: compute indicators once per symbol instead of once per past bar.
* Password change and an audit log.

## Out of scope until explicitly approved
Real-money order execution of any kind.
