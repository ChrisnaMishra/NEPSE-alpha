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
from app.models import User, WatchlistItem  # noqa: E402
from app.services.market_data.simulator import generate  # noqa: E402
from app.services.market_data.storage import upsert_series  # noqa: E402

DEMO = [
    ("NP", "DEMO-NPBANK", "Demo Nepal Bank (simulated)", "Banking", 420, 0.0006, 0.016),
    ("NP", "DEMO-NPHYDRO", "Demo Hydro Power (simulated)", "Hydropower", 260, -0.0004, 0.024),
    ("NP", "DEMO-NPINS", "Demo Life Insurance (simulated)", "Insurance", 780, 0.0002, 0.019),
    ("IN", "DEMO-INIT", "Demo India IT Services (simulated)", "IT", 1500, 0.0005, 0.014),
    ("IN", "DEMO-INBANK", "Demo India Private Bank (simulated)", "Banking", 950, 0.0003, 0.015),
    ("IN", "DEMO-INAUTO", "Demo India Autos (simulated)", "Automobile", 620, -0.0003, 0.018),
    ("US", "DEMO-USTECH", "Demo US Software (simulated)", "Technology", 180, 0.0007, 0.02),
    ("US", "DEMO-USENERGY", "Demo US Energy (simulated)", "Energy", 75, -0.0002, 0.017),
    ("US", "DEMO-USHEALTH", "Demo US Healthcare (simulated)", "Healthcare", 140, 0.0003, 0.012),
]


def main() -> None:
    Base.metadata.create_all(engine)
    check_schema()
    db = SessionLocal()
    try:
        owner = db.query(User).order_by(User.id).first()  # the watchlist is personal; prices are shared
        for i, (mkt, sym, name, sector, px, drift, vol) in enumerate(DEMO):
            s = generate(mkt, sym, days=420, start_price=px, drift=drift, vol=vol, seed=100 + i)
            res = upsert_series(db, s, name=name, sector=sector)
            print(f"{mkt} {sym}: +{res['inserted']} new, {res['updated']} updated (simulated)")
            if owner and i % 3 == 0 and not db.query(WatchlistItem).filter_by(
                    user_id=owner.id, instrument_id=res["instrument_id"]).first():
                db.add(WatchlistItem(user_id=owner.id, instrument_id=res["instrument_id"], note="demo"))
        db.commit()
        if owner is None:
            print("No login yet, so no demo watchlist was added. Create one with create_user.py and run this again.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
