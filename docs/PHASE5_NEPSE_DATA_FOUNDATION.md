# Phase 5 — NEPSE Data Foundation

Status: research and implementation plan (2026-12-22)
Owner: NEPSE Alpha project owner
Branch: `phase5/nepse-data-foundation`

## Objective

Build a reliable, auditable NEPSE end-of-day data pipeline before enabling public-market signals or model training. Preserve the existing CSV import path and deterministic analytics. Do not represent sample, simulated, scraped, cached, or imported records as live exchange data.

## Findings from the current repository

- The bulk importer already has a `nepse_price` layout, but its status document says it was tested only with constructed samples.
- Data quality checks, deduplication/upsert, provenance fields and a stale-data gate already exist.
- The existing market-data guide says NEPSE trades Sunday–Thursday. This needs immediate verification: a recently published independent dataset describes a switch to Monday–Friday sessions around 2026-04-06. Do not change the calendar based on a third-party README alone; verify against dated NEPSE notices or actual exchange session records first.
- The app currently has no NEPSE live/delayed feed and no approved ML model trained on real NEPSE history.

## Source research — candidates, not endorsements

1. **NEPSE official data / data-use procedure**
   - Primary source to investigate for official EOD history, current data endpoints, API eligibility, permitted storage, redistribution and commercial use.
   - A publicly circulated copy of the Data Usage Procedure 2077 contains tariff rows for commercial data distribution and a one-time installation charge. Treat the document as a lead, not a current quote; obtain the current official procedure and written confirmation from NEPSE before any commercial redistribution.
   - Reference: https://content.sharesansar.com/photos/FEB12/Dec%202/API_NEPSE.PDF

2. **ShareSansar public market pages**
   - Useful as a secondary comparison source for end-of-day values and historical coverage.
   - Publicly readable pages do not automatically grant permission to scrape, store, republish or commercially redistribute the data. Do not add an automated collector until the site's current terms/robots policy and permission are checked.
   - Reference: https://www.sharesansar.com/

3. **Public community archives**
   - Examples found during research:
     - https://github.com/srijankarki07/nepse-data
     - https://github.com/OmitNomis/ShareSansarScraper
     - https://huggingface.co/datasets/AnkitSanjyal/nepse-market-data
   - These can help inspect schemas, identify validation checks and compare values. They are not automatically licensed inputs for NEPSE Alpha. Review each project's data licence, provenance and upstream source before importing or redistributing anything. Keep any comparison dataset quarantined until approved.

## Pipeline design

### A. Canonical daily bar schema

Required fields:
- market = NEPSE
- symbol
- session_date (exchange session date, not machine date)
- open, high, low, close
- volume
- turnover (nullable until source provides it)
- source_name
- source_record_id or source_file_hash
- retrieved_at_utc
- data_status = historical or imported (never live unless a verified authorised live feed exists)
- raw_payload_hash

Do not silently fill missing values with zero. Do not infer a trading session from calendar weekdays.

### B. Import stages

1. Preserve original file unmodified in a quarantined import area.
2. Identify source, licence/permission status, file format and declared date range.
3. Parse to a staging table; retain original row numbers and raw values.
4. Validate schema, date range, duplicate symbol/session pairs, OHLC bounds, positive prices, volume and turnover arithmetic where applicable.
5. Compare counts against the source's own stated totals when available.
6. Cross-check a sample of sessions and symbols against an independent source.
7. Reject ambiguous/conflicting rows; never choose a value by guess.
8. Promote only validated records into canonical storage with provenance.
9. Record import summary: accepted, rejected, duplicates, warnings, coverage and hashes.

### C. Quality gates before indicators or ML

- No duplicate (symbol, session_date) keys.
- OHLC relationships are valid.
- Missing values remain missing, not zero.
- Stale and incomplete histories are clearly flagged.
- Corporate-action discontinuities are flagged; do not auto-adjust without verified action records.
- No model training on simulated or unverified data.
- Signals must display source, status, last session and quality warnings.

### D. Calendar correction

The existing Sunday–Thursday assumption may be stale. Before editing code:
- collect dated official trading calendar/holiday notices spanning the reported transition;
- compare actual exchange session dates around April 2026;
- write regression tests for the old and new regimes, holidays and exceptional closures;
- store session dates as source-observed facts wherever possible rather than relying only on a weekday constant.

## Acceptance criteria

Phase 5 is not complete until:
- At least 5 real NEPSE symbols have at least 1.5 years of traceable, permitted EOD history (or the limitation is explicitly documented).
- At least 20 sessions are independently spot-checked across symbols and dates.
- Import is idempotent: re-importing the same file creates no duplicate bars.
- Bad/conflicting files fail safely with a useful report.
- Source and data status are visible in the UI/API.
- Calendar tests reflect verified exchange sessions.
- All existing SQLite and PostgreSQL CI tests continue to pass.
- No private portfolio, credentials, API keys or personal information are committed.

## Work order

1. Verify repository baseline and existing import/quality implementation.
2. Confirm source permissions and obtain a legitimate sample file.
3. Build/extend importer tests from real, redacted sample files.
4. Resolve the 2026 calendar transition with official evidence.
5. Import a small validated history set and verify it end-to-end.
6. Expand history only after the acceptance gates pass.
7. Train/evaluate ML only after real-data quality gates pass.

## Explicitly not part of this phase

- Bypassing access controls, authentication or rate limits.
- Scraping sites contrary to their terms.
- Republishing third-party datasets without permission.
- Pretending a free community archive is an official NEPSE feed.
- Enabling live trading or real-money order execution.
- Adding a paid data provider or paid LLM without the owner's explicit approval.

## Research references

- NEPSE Data Usage Procedure copy (verify current official version): https://content.sharesansar.com/photos/FEB12/Dec%202/API_NEPSE.PDF
- ShareSansar: https://www.sharesansar.com/
- Community archive schema/provenance reference: https://github.com/srijankarki07/nepse-data
- ShareSansar scraper project: https://github.com/OmitNomis/ShareSansarScraper
- Hugging Face NEPSE dataset documentation: https://huggingface.co/datasets/AnkitSanjyal/nepse-market-data

---
This document records research leads and engineering requirements. It is not a legal opinion, a data licence, or proof that any third-party dataset may be reused.
