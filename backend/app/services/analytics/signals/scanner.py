"""Stock scanner: latest indicator snapshot per instrument, then filters."""
from __future__ import annotations

import math

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Instrument, WatchlistItem
from app.services.analytics.indicators.core import compute_all
from app.services.market_data.storage import load_bars


def snapshot(db: Session, inst: Instrument, benchmark_roc60: float | None = None) -> dict | None:
    df = load_bars(db, inst)
    if len(df) < 2:
        return None
    f = compute_all(df)
    r, p = f.iloc[-1], f.iloc[-2]

    def n(x):
        return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), 4)

    trend = "up" if pd.notna(r["sma50"]) and r["close"] > r["sma50"] and (pd.isna(r["sma200"]) or r["sma50"] > r["sma200"]) \
        else "down" if pd.notna(r["sma50"]) and r["close"] < r["sma50"] else "sideways"
    return {"symbol": inst.symbol, "name": inst.name, "market": inst.market, "sector": inst.sector,
            "is_index": bool(inst.is_index), "date": str(r["date"]), "close": n(r["close"]),
            "change_pct": n(r["close"] / p["close"] - 1), "volume": n(r["volume"]),
            "volume_ratio": n(r["volume"] / r["vol_avg20"]) if pd.notna(r["vol_avg20"]) and r["vol_avg20"] else None,
            "rsi14": n(r["rsi14"]), "macd_hist": n(r["macd_hist"]), "sma50": n(r["sma50"]), "sma200": n(r["sma200"]),
            "roc20": n(r["roc20"]), "roc60": n(r["roc60"]), "volatility": n(r["vol20"]), "trend": trend,
            "rs_vs_index": n((1 + r["roc60"]) / (1 + benchmark_roc60) - 1)
            if benchmark_roc60 is not None and pd.notna(r["roc60"]) else None,
            "pe_ratio": inst.pe_ratio, "pb_ratio": inst.pb_ratio, "market_cap": inst.market_cap,
            "data_status": r["data_status"], "source": r["source"]}


def scan(db: Session, market: str | None = None, watchlist_only: bool = False, filters: dict | None = None,
         include_indices: bool = False, user_id: int | None = None) -> list[dict]:
    q = select(Instrument)
    if market:
        q = q.where(Instrument.market == market.upper())
    if watchlist_only:
        q = q.where(Instrument.id.in_(select(WatchlistItem.instrument_id).where(WatchlistItem.user_id == user_id)))
    out = []
    bench_cache: dict[str, float | None] = {}
    for inst in db.scalars(q):
        if inst.is_index and not include_indices:
            continue
        if inst.market not in bench_cache:
            bench_cache[inst.market] = benchmark_roc60(db, inst.market)
        s = snapshot(db, inst, bench_cache[inst.market])
        if s and _passes(s, filters or {}):
            out.append(s)
    return sorted(out, key=lambda s: (s["roc20"] is None, -(s["roc20"] or 0)))


def benchmark_instrument(db: Session, market: str) -> Instrument | None:
    """The market's primary index (first listed in MARKETS), else any imported index."""
    from app.core.markets import get_market
    idx = db.scalars(select(Instrument).where(Instrument.market == market, Instrument.is_index == 1)).all()
    primary = get_market(market).indices[0]
    return next((i for i in idx if i.name == primary), idx[0] if idx else None)


def benchmark_roc60(db: Session, market: str) -> float | None:
    inst = benchmark_instrument(db, market)
    if inst is None:
        return None
    df = load_bars(db, inst)
    if len(df) < 61:
        return None
    return float(df["close"].iloc[-1] / df["close"].iloc[-61] - 1)


def _passes(s: dict, f: dict) -> bool:
    def rng(key, lo_key, hi_key):
        v = s.get(key)
        lo, hi = f.get(lo_key), f.get(hi_key)
        if lo is None and hi is None:
            return True
        if v is None:
            return False
        return (lo is None or v >= lo) and (hi is None or v <= hi)

    checks = [rng("close", "min_price", "max_price"), rng("change_pct", "min_change", "max_change"),
              rng("volume", "min_volume", None), rng("rsi14", "min_rsi", "max_rsi"),
              rng("volatility", None, "max_volatility"), rng("roc20", "min_rs", None),
              rng("pe_ratio", None, "max_pe"), rng("rs_vs_index", "min_rs_index", None), rng("market_cap", "min_market_cap", None)]
    if f.get("trend") and s["trend"] != f["trend"]:
        return False
    if f.get("macd_positive") is not None and s["macd_hist"] is not None and (s["macd_hist"] > 0) != f["macd_positive"]:
        return False
    if f.get("above_sma50") is not None and s["sma50"] is not None and (s["close"] > s["sma50"]) != f["above_sma50"]:
        return False
    return all(checks)
