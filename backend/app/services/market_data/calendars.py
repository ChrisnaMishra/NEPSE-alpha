"""Exchange holiday calendars stored in the DB and mirrored in memory for fast lookups.
No holiday lists are bundled: import the official list published by each exchange."""
from __future__ import annotations

import io

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.markets import MARKETS, get_market, set_holidays
from app.models import ExchangeHoliday


def load_into_memory(db: Session) -> None:
    for code in MARKETS:
        days = db.scalars(select(ExchangeHoliday.date).where(ExchangeHoliday.market == code)).all()
        set_holidays(code, list(days))


def import_csv(db: Session, market: str, content: bytes | str) -> dict:
    m = get_market(market)
    text = content.decode("utf-8-sig") if isinstance(content, bytes) else content
    df = pd.read_csv(io.StringIO(text))
    df.columns = [str(c).strip().lower() for c in df.columns]
    if "date" not in df.columns:
        raise ValueError("CSV needs a 'date' column (optional 'description')")
    dates = pd.to_datetime(df["date"], errors="coerce")
    if dates.isna().any():
        raise ValueError(f"{int(dates.isna().sum())} rows have unreadable dates")
    desc = df["description"].fillna("").astype(str) if "description" in df.columns else pd.Series([""] * len(df))
    existing = {h.date: h for h in db.scalars(select(ExchangeHoliday).where(ExchangeHoliday.market == m.code))}
    inserted = 0
    for d, text_ in zip(dates.dt.date, desc, strict=True):
        if d in existing:
            existing[d].description = text_[:200]
        else:
            db.add(ExchangeHoliday(market=m.code, date=d, description=text_[:200]))
            inserted += 1
    db.commit()
    load_into_memory(db)
    return {"market": m.code, "inserted": inserted, "total": len(existing) + inserted}


def list_holidays(db: Session, market: str) -> list[dict]:
    rows = db.scalars(select(ExchangeHoliday).where(ExchangeHoliday.market == get_market(market).code)
                      .order_by(ExchangeHoliday.date))
    return [{"id": h.id, "date": str(h.date), "description": h.description} for h in rows]
