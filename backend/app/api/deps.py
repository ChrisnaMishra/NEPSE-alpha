from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.companies import COMPANIES
from app.models import Instrument
from app.services.market_data.storage import find_instrument, get_or_create_instrument


def require_instrument(db: Session, market: str, symbol: str) -> Instrument:
    inst = find_instrument(db, market, symbol)
    if inst is None:
        raise HTTPException(404, f"{symbol.upper()} not found in market {market.upper()}. Import data first.")
    return inst


def require_company(db: Session, market: str, symbol: str) -> Instrument:
    """Like require_instrument, but a listed NEPSE company may be used before it has any prices."""
    if market == "NP" and symbol.upper() in COMPANIES:
        return get_or_create_instrument(db, market, symbol)
    return require_instrument(db, market, symbol)


def fundamentals_of(inst: Instrument) -> dict | None:
    if inst.pe_ratio is None:
        return None
    return {"pe_ratio": inst.pe_ratio, "pb_ratio": inst.pb_ratio, "source": inst.fundamentals_source}
