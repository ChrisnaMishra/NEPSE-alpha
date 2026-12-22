# NEPSE Alpha — repository audit

Audit date: 2026-12-22  
Audit branch: `phase5/nepse-data-foundation`  
Base branch: `main`  
Scope: repository structure, authentication/security, database ownership, API routes, market data ingestion/quality, NEPSE calendar, signals, backtesting, paper trading, ML serving/training, PWA/mobile shell, Docker configuration, documentation and CI.

This is a source-code and CI review. It is not a production penetration test, independent financial-model validation, real-file importer certification, or physical Android test.

## Executive result

**Not production-ready and not yet ready for public multi-user hosting.** The app has a functioning development foundation and CI coverage, but important data-ownership, market-data, deployment and financial-model gaps remain. Real-money execution remains disabled.

## Confirmed blockers

### P0 — Multi-user data isolation (resolved on this branch)

**Resolved:** migration 0005 and owner-scoped routes now separate each login's holdings, watchlist, paper accounts and alerts, with cross-user tests. The original finding is kept below for the record.

The authentication layer supports a user table and session cookies, but personal records such as holdings, watchlists, paper accounts, alert rules/events and signal history are not associated with a user ID. Their API queries are global. A second authenticated login would be able to see and modify the same records.

**Action:** keep one trusted login only and do not expose the app to public or multi-user access. A proper fix requires owner foreign keys, migrations, owner-scoped reads/writes/exports, and cross-user authorization tests. The limitation is now called out in `docs/SECURITY.md`.

### P1 — Market data is not production-certified

- No authorised live/delayed NEPSE feed is integrated.
- NEPSE and NSE importers have not been validated against real source files; repository issue #4 tracks this.
- Publicly readable data is not automatically licensed for scraping, storage or redistribution.
- The Phase 5 design calls for source/file hashes and row-level provenance, but the current persisted bar model only stores a source label, status and ingestion timestamp.
- Holiday calendars are empty until an operator imports them. Market-open status explicitly ignores holidays when none are loaded.
- Rights issues and cash dividends are not adjusted; only split/bonus adjustments are implemented.

**Action:** do not label imported/simulated data as live. Certify source permissions, sample files, session dates, holiday files and corporate-action treatment before relying on signals or models.

### P1 — Deployment and mobile release are incomplete

- Docker Compose is configured, but the full stack has not been run end-to-end; repository issue #5 tracks this.
- No HTTPS production deployment or persistent hosted database has been configured.
- PWA installation and service-worker behavior have not been tested on a physical Android device.
- Offline support caches the static app shell/assets only; API-backed data still requires the backend and network.

**Action:** keep the PWA as a development build until hosting, persistent storage, backups, HTTPS, Android installation and authenticated/offline behavior are verified.

## High-priority correctness and security work

1. **Password change (resolved on this branch).** Settings now has a password form; changing it signs out every other session (issue #6).
2. **No general API rate limiting or audit log.** Login lockout is per user only; privileged actions and data changes are not audit-trailed.
3. **Future-dated market bars were not rejected.** A future-dated price could previously pass the paper-trading age check. A quality-gate rejection, paper-fill rejection and regression tests have now been added.
4. **Backfilled signal provenance was not point-in-time.** Backfill used provenance from the complete series for every historical signal. It now derives provenance from the truncated data available at that signal date.
5. **NEPSE weekday documentation was stale.** The old market-data and installation guides still said Sunday–Thursday. They now state Sunday–Thursday through 2026-04-05 and Monday–Friday from 2026-04-06. This date is supported by contemporaneous reporting; official session records/notices should remain the source of truth.
6. **Mobile bottom navigation was claimed but absent in the actual app component.** It has now been added for Home, Markets, Scan, Portfolio and Paper.
7. **Financial fee/tax assumptions need verification.** The NEPSE fee model includes a Rs. 25 DP charge on both sides and does not calculate capital-gains tax in paper-trading realised P/L. Broker schedules and official tax/DP rules should be reconciled before presenting P/L as net of all charges. India/US fee assumptions also need current-market verification.
8. **Backtest data-quality gate (resolved on this branch).** Failed or stale data now blocks a backtest of the chosen stocks. When a portfolio backtest covers all stocks, unusable ones are left out and listed in the result.
9. **Duplicate import dates (partly resolved on this branch).** Conflicting rows for one date are now rejected instead of silently keeping the last. A staging/validation report should preserve original row numbers and conflicting values.
10. **No password/session audit trail or session cleanup policy.** Expired sessions remain stored; add scheduled cleanup and audit events.

## Existing known follow-ups

- #4 — Test importers with real NEPSE/NSE files.
- #5 — Run Docker setup end-to-end.
- #6 — Add password change (done on this branch).
- #7 — Speed up signal backfill while preserving identical results and no look-ahead.
- #10 — Current Phase 5/mobile/data-foundation PR.

## Work completed during this audit

- Corrected a historical NEPSE weekday regression test that used a Friday date after the new regime began.
- Added five-tab mobile bottom navigation.
- Added a data-quality failure for future-dated bars.
- Added a direct future-date guard to paper fills.
- Added regression tests for future-dated market data and paper orders.
- Corrected historical signal backfill to use point-in-time provenance.
- Updated outdated NEPSE weekday instructions in the market-data and installation guides.
- Documented data ownership and the remaining deployment controls in the security guide.
- Fixed the demo script, the upgrade of databases seeded before a login existed, and the missing warning when the database needs upgrading.

## CI and release gates

CI run 22 passed all three jobs (backend, PostgreSQL and frontend). Run 23 passed all three jobs, including the mobile navigation change. Run 24 passed all three jobs, including the future-date quality test. Later commits adding the paper-order test, provenance correction and documentation updates require their own latest-head CI run to finish successfully.

Do not merge this PR until the latest-head CI is green and the manual release gates above are addressed. Do not treat green CI as proof of authorised market data, production security, deployment or Android device compatibility.
