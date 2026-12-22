"""Tracking of user-entered holdings: valuation, P/L, exposure and risk."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Holding
from app.services.market_data.storage import load_bars
from app.services.risk_engine.sizing import historical_var


def portfolio_summary(db: Session, user_id: int) -> dict:
    holdings = db.scalars(select(Holding).where(Holding.user_id == user_id)).all()
    rows, closes = [], {}
    for h in holdings:
        bars = load_bars(db, h.instrument)
        last = bars.iloc[-1] if not bars.empty else None
        px = float(last["close"]) if last is not None else None
        value = h.quantity * px if px is not None else None
        cost = h.quantity * h.avg_price
        rows.append({"id": h.id, "symbol": h.instrument.symbol, "market": h.instrument.market,
                     "currency": h.instrument.currency, "sector": h.instrument.sector or "Unclassified",
                     "quantity": h.quantity, "avg_price": h.avg_price, "cost": round(cost, 2),
                     "last_price": px, "price_date": str(last["date"]) if last is not None else None,
                     "data_status": last["data_status"] if last is not None else "no_data",
                     "market_value": None if value is None else round(value, 2),
                     "unrealized_pnl": None if value is None else round(value - cost, 2),
                     "unrealized_pct": None if value is None else round(value / cost - 1, 6)})
        if not bars.empty:
            closes[h.id] = bars.set_index("date")["close"].astype(float)

    by_ccy: dict[str, dict] = {}
    for r in rows:
        c = by_ccy.setdefault(r["currency"], {"cost": 0.0, "priced_cost": 0.0, "unpriced": 0,
                                              "market_value": 0.0, "sectors": {}})
        c["cost"] += r["cost"]
        if r["market_value"] is not None:
            c["priced_cost"] += r["cost"]
            c["market_value"] += r["market_value"]
            c["sectors"][r["sector"]] = c["sectors"].get(r["sector"], 0) + r["market_value"]
        else:
            c["unpriced"] += 1
    for c in by_ccy.values():
        mv = c["market_value"]
        # Profit compares only shares that have a price; one without a price is unknown, not a loss.
        priced = c.pop("priced_cost")
        c["unrealized_pnl"] = round(mv - priced, 2) if priced else None
        c["unrealized_pct"] = round(mv / priced - 1, 6) if priced else None
        c["sector_weights"] = {k: round(v / mv, 4) for k, v in c["sectors"].items()} if mv else {}
        del c["sectors"]
        c["cost"], c["market_value"] = round(c["cost"], 2), round(mv, 2) if priced else None

    risk = None
    valued = [r for r in rows if r["market_value"] and r["id"] in closes]
    if valued:
        weights = pd.Series({r["id"]: r["market_value"] for r in valued})
        weights /= weights.sum()
        rets = pd.DataFrame({k: closes[k] for k in weights.index}).sort_index().pct_change().dropna()
        if len(rets) > 20:
            port = rets.mul(weights, axis=1).sum(axis=1)
            risk = {"annualized_volatility": round(float(port.std() * np.sqrt(252)), 4),
                    "var_95_1d": round(historical_var(port, 0.95), 4),
                    "largest_position_weight": round(float(weights.max()), 4),
                    "note": "Weights mix currencies at face value; treat cross-currency risk as approximate."}
    return {"holdings": rows, "totals_by_currency": by_ccy, "risk": risk}
