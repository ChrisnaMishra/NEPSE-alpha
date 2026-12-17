from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Instrument
from app.services.market_data.storage import find_instrument


def require_instrument(db: Session, market: str, symbol: str) -> Instrument:
    inst = find_instrument(db, market, symbol)
    if inst is None:
        raise HTTPException(404, f"{symbol.upper()} not found in market {market.upper()}. Import data first.")
    return inst


def fundamentals_of(inst: Instrument) -> dict | None:
    if inst.pe_ratio is None:
        return None
    return {"pe_ratio": inst.pe_ratio, "pb_ratio": inst.pb_ratio, "source": inst.fundamentals_source}
