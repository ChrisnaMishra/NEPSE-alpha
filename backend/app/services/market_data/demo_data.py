"""Clearly-labelled SIMULATED demo stocks (DEMO-* symbols), shared by seed_demo.py and demo mode."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import WatchlistItem
from app.services.market_data.simulator import generate
from app.services.market_data.storage import upsert_series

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


def load_demo_prices(db: Session) -> list[dict]:
    """Create or refresh the demo stocks so their latest bar is recent."""
    out = []
    for i, (market, symbol, name, sector, price, drift, vol) in enumerate(DEMO):
        series = generate(market, symbol, days=420, start_price=price, drift=drift, vol=vol, seed=100 + i)
        out.append({"market": market, "symbol": symbol, **upsert_series(db, series, name=name, sector=sector)})
    return out


def add_demo_watchlist(db: Session, user_id: int, loaded: list[dict]) -> None:
    """The first demo stock of each market, once."""
    for item in loaded[::3]:
        if not db.query(WatchlistItem).filter_by(user_id=user_id, instrument_id=item["instrument_id"]).first():
            db.add(WatchlistItem(user_id=user_id, instrument_id=item["instrument_id"], note="demo"))
    db.commit()
