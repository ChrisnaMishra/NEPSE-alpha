"""Companies and mutual funds listed on NEPSE: symbol, name and sector only, never prices.

Checked on 2026-12-23: each one is on two current public lists (merolagani.com, moneymitra.com)
or traded that day. Promoter shares, debentures and bonds are left out. Companies list and merge
through the year, so update data/nepse_companies.csv now and then. NEPSE's own list is final.
"""
from __future__ import annotations

import csv
from pathlib import Path

CHECKED_ON = "2026-12-23"
_FILE = Path(__file__).resolve().parents[1] / "data" / "nepse_companies.csv"

with _FILE.open(encoding="utf-8", newline="") as _f:
    COMPANIES: dict[str, dict] = {r["symbol"]: r for r in csv.DictReader(_f)}
