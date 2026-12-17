"""Synthetic price generator for demos and tests.

Output is always tagged data_status='simulated' and should only be stored under
DEMO-* symbols. It is NOT market data."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

from app.core.markets import is_trading_day
from app.services.market_data.base import PriceSeries


def generate(market: str, symbol: str, days: int = 400, start_price: float = 100.0,
             drift: float = 0.0003, vol: float = 0.018, seed: int = 0,
             end: date | None = None) -> PriceSeries:
    rng = np.random.default_rng(seed)
    end = end or date.today()
    dates: list[date] = []
    d = end
    while len(dates) < days:
        if is_trading_day(market, d):
            dates.append(d)
        d -= timedelta(days=1)
    dates.reverse()
    rets = rng.normal(drift, vol, size=days)
    close = start_price * np.exp(np.cumsum(rets))
    open_ = np.concatenate([[start_price], close[:-1]]) * (1 + rng.normal(0, vol / 4, size=days))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, vol / 2, size=days)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, vol / 2, size=days)))
    volume = rng.lognormal(mean=11, sigma=0.5, size=days).round()
    df = pd.DataFrame({"date": dates, "open": open_.round(2), "high": high.round(2),
                       "low": low.round(2), "close": close.round(2), "volume": volume})
    return PriceSeries(market.upper(), symbol.upper(), df, "local_simulator", "simulated")
