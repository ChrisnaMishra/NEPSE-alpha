"""End-of-day job: record today's signals, evaluate alerts, save printable reports.

Run after importing/refreshing the day's data, e.g. from Windows Task Scheduler:
    <venv>\\Scripts\\python.exe scripts\\daily_run.py
Uses only stored data; fetches nothing and places no orders.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database.session import SessionLocal, check_schema  # noqa: E402
from app.models import User  # noqa: E402
from app.services.analytics.reports.daily import daily_report, render_html  # noqa: E402
from app.services.market_data.calendars import load_into_memory  # noqa: E402
from app.services.tracking.alerts import evaluate_all  # noqa: E402
from app.services.tracking.history import record_current  # noqa: E402

OUT = ROOT / "data" / "reports"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    check_schema()
    db = SessionLocal()
    try:
        load_into_memory(db)
        print("signals:", record_current(db))
        print("alerts:", evaluate_all(db))
        # Personal sections (alerts, paper accounts) are only written when there is a single owner.
        users = db.query(User.id).limit(2).all()
        owner = users[0][0] if len(users) == 1 else None
        for market in ("NP", "IN", "US"):
            rep = daily_report(db, market, owner)
            if not rep["instruments"]:
                continue
            path = OUT / f"{market}-{rep['latest_bar_date']}.html"
            path.write_text(render_html(rep), encoding="utf-8")
            print("report:", path)
    finally:
        db.close()


if __name__ == "__main__":
    main()
