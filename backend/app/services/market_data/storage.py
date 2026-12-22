"""Persist and load price series. Upserts by (instrument, date) so re-imports never duplicate."""
from __future__ import annotations

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.companies import COMPANIES
from app.core.config import settings
from app.core.markets import get_market
from app.models import CorporateAction, Instrument, PriceBar
from app.services.market_data.base import PriceSeries


def get_or_create_instrument(db: Session, market: str, symbol: str, name: str = "",
                             exchange: str | None = None, sector: str | None = None,
                             is_index: bool = False) -> Instrument:
    m = get_market(market)
    inst = db.scalar(select(Instrument).where(Instrument.market == m.code, Instrument.symbol == symbol.upper()))
    if inst is None:
        if m.code == "NP" and (known := COMPANIES.get(symbol.upper())):
            name, sector = name or known["name"], sector or known["sector"]
        inst = Instrument(market=m.code, symbol=symbol.upper(), name=name or symbol.upper(),
                          exchange=exchange or m.exchanges[0], currency=m.currency, sector=sector,
                          is_index=int(is_index))
        db.add(inst)
        db.flush()
    return inst


def find_instrument(db: Session, market: str, symbol: str) -> Instrument | None:
    return db.scalar(select(Instrument).where(Instrument.market == market.upper(),
                                              Instrument.symbol == symbol.upper()))


def upsert_series(db: Session, series: PriceSeries, name: str = "", sector: str | None = None,
                  is_index: bool = False) -> dict:
    if settings.allow_signup and series.data_status != "simulated":
        raise ValueError("A server that is open to the public may only hold simulated prices")
    inst = get_or_create_instrument(db, series.market, series.symbol, name=name, sector=sector,
                                    is_index=is_index)
    existing = {b.date: b for b in db.scalars(select(PriceBar).where(PriceBar.instrument_id == inst.id))}
    inserted = updated = 0
    for row in series.bars.itertuples(index=False):
        bar = existing.get(row.date)
        vals = dict(open=float(row.open), high=float(row.high), low=float(row.low),
                    close=float(row.close), volume=float(row.volume or 0),
                    source=series.source, data_status=series.data_status)
        if bar is None:
            db.add(PriceBar(instrument_id=inst.id, date=row.date, **vals))
            inserted += 1
        else:
            for k, v in vals.items():
                setattr(bar, k, v)
            updated += 1
    db.commit()
    return {"instrument_id": inst.id, "symbol": inst.symbol, "market": inst.market,
            "inserted": inserted, "updated": updated, "data_status": series.data_status,
            "source": series.source}


def load_bars(db: Session, instrument: Instrument, adjusted: bool = True) -> pd.DataFrame:
    """Bars for an instrument. With adjusted=True, prices before each split/bonus ex-date are
    divided by the action factor and volumes multiplied by it, so history is comparable."""
    rows = db.execute(
        select(PriceBar.date, PriceBar.open, PriceBar.high, PriceBar.low, PriceBar.close,
               PriceBar.volume, PriceBar.source, PriceBar.data_status)
        .where(PriceBar.instrument_id == instrument.id).order_by(PriceBar.date)
    ).all()
    df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume",
                                     "source", "data_status"])
    df.attrs["adjusted"] = False
    if adjusted and not df.empty:
        actions = db.scalars(select(CorporateAction).where(CorporateAction.instrument_id == instrument.id)).all()
        df = apply_adjustments(df, [(a.ex_date, a.factor) for a in actions])
    return df


def apply_adjustments(df: pd.DataFrame, actions: list[tuple]) -> pd.DataFrame:
    """actions: (ex_date, factor). Pure function so it can be tested independently."""
    if not actions:
        return df
    df = df.copy()
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = df[col].astype(float)
    for ex_date, factor in actions:
        if factor <= 0:
            raise ValueError("adjustment factor must be positive")
        before = df["date"] < ex_date
        df.loc[before, ["open", "high", "low", "close"]] /= factor
        df.loc[before, "volume"] *= factor
    df.attrs["adjusted"] = True
    return df


def provenance(df: pd.DataFrame) -> dict:
    if df.empty:
        return {"source": None, "data_status": None, "as_of": None}
    last = df.iloc[-1]
    statuses = sorted(set(df["data_status"]))
    return {"source": last["source"], "data_status": last["data_status"],
            "mixed_statuses": statuses if len(statuses) > 1 else None, "as_of": str(last["date"]),
            "adjusted_for_corporate_actions": bool(df.attrs.get("adjusted", False))}
