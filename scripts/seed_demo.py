"""Load clearly-labelled SIMULATED demo data so the dashboard has something to show.

Symbols are prefixed DEMO- and every bar is stored with data_status='simulated'.
No real company or index is given synthetic prices. Index cards stay 'no data'
until you import real index CSVs.

Usage (from the backend folder):  python ../scripts/seed_demo.py
Create your login first (scripts/create_user.py) to also get a demo watchlist.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "backend"))

import app.models  # noqa: E402,F401
from app.database.session import Base, SessionLocal, check_schema, engine  # noqa: E402
from app.models import User  # noqa: E402
from app.services.market_data.demo_data import add_demo_watchlist, load_demo_prices  # noqa: E402


def main() -> None:
    Base.metadata.create_all(engine)
    check_schema()
    db = SessionLocal()
    try:
        owner = db.query(User).order_by(User.id).first()  # the watchlist is personal; prices are shared
        loaded = load_demo_prices(db)
        for r in loaded:
            print(f"{r['market']} {r['symbol']}: +{r['inserted']} new, {r['updated']} updated (simulated)")
        if owner is not None:
            add_demo_watchlist(db, owner.id, loaded)
        else:
            print("No login yet, so no demo watchlist was added. Create one with create_user.py and run this again.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
