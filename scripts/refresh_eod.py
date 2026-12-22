"""Refresh US end-of-day data from Alpha Vantage for every US watchlist symbol.

Schedule with Windows Task Scheduler (daily after US close), e.g.:
  schtasks /Create /SC DAILY /ST 07:00 /TN NepseEOD /TR "C:\\dev\\nepse\\backend\\.venv\\Scripts\\python.exe C:\\dev\\nepse\\scripts\\refresh_eod.py"
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "backend"))

import app.models  # noqa: E402,F401
from app.database.session import SessionLocal  # noqa: E402
from app.models import Instrument, WatchlistItem  # noqa: E402
from app.services.market_data.refresh import refresh_us  # noqa: E402


def main() -> int:
    db = SessionLocal()
    try:
        syms = [i.symbol for i in db.query(Instrument).join(WatchlistItem, WatchlistItem.instrument_id == Instrument.id)
                .filter(Instrument.market == "US") if not i.symbol.startswith("DEMO-")]
        if not syms:
            print("No real US symbols on the watchlist.")
            return 0
        res = refresh_us(db, syms, pause_seconds=13)  # free tier allows ~5 requests/minute
        print(res)
        return 1 if res["failed"] else 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
