"""Strategies emit a target position (1 = long, 0 = flat) per bar using data up to that bar only.
Long-only by design: short selling is not available to retail investors on NEPSE and is
restricted in India's cash market."""
from __future__ import annotations

import pandas as pd

from app.services.analytics.indicators.core import rsi, sma


def sma_crossover(df: pd.DataFrame, fast: int = 20, slow: int = 50) -> pd.Series:
    f, s = sma(df["close"], fast), sma(df["close"], slow)
    return (f > s).astype(int).where(s.notna(), 0)


def rsi_reversion(df: pd.DataFrame, period: int = 14, low: float = 30, high: float = 55) -> pd.Series:
    r = rsi(df["close"], period)
    pos, state = [], 0
    for v in r:
        if pd.notna(v):
            if state == 0 and v < low:
                state = 1
            elif state == 1 and v > high:
                state = 0
        pos.append(state)
    return pd.Series(pos, index=df.index)


def buy_and_hold(df: pd.DataFrame) -> pd.Series:
    return pd.Series(1, index=df.index)


STRATEGIES = {
    "sma_crossover": {"fn": sma_crossover, "params": {"fast": 20, "slow": 50},
                      "description": "Long when SMA(fast) > SMA(slow), flat otherwise."},
    "rsi_reversion": {"fn": rsi_reversion, "params": {"period": 14, "low": 30, "high": 55},
                      "description": "Buy when RSI < low, exit when RSI > high."},
    "buy_and_hold": {"fn": buy_and_hold, "params": {}, "description": "Benchmark: hold throughout."},
}
