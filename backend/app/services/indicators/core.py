"""Causal technical indicators (no look-ahead: each value uses only current and past bars).

Conventions match common charting packages:
* EMA: alpha = 2/(n+1), seeded with the SMA of the first n values.
* RSI / ATR: Wilder smoothing (alpha = 1/n), seeded with the simple mean of the first n values.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def _seeded_ewm(s: pd.Series, n: int, alpha: float) -> pd.Series:
    values = s.to_numpy(dtype=float)
    out = np.full(len(values), np.nan)
    valid = np.flatnonzero(~np.isnan(values))
    if len(valid) < n:
        return pd.Series(out, index=s.index)
    start = valid[0]
    seed_end = start + n - 1
    out[seed_end] = values[start:seed_end + 1].mean()
    for i in range(seed_end + 1, len(values)):
        out[i] = alpha * values[i] + (1 - alpha) * out[i - 1]
    return pd.Series(out, index=s.index)


def ema(s: pd.Series, n: int) -> pd.Series:
    return _seeded_ewm(s, n, 2.0 / (n + 1))


def wilder(s: pd.Series, n: int) -> pd.Series:
    return _seeded_ewm(s, n, 1.0 / n)


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    delta = close.diff()
    gain = wilder(delta.clip(lower=0), n)
    loss = wilder((-delta).clip(lower=0), n)
    rs = gain / loss
    out = 100 - 100 / (1 + rs)
    out[(loss == 0) & gain.notna()] = 100.0
    return out


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    return pd.DataFrame({"macd": line, "signal": sig, "hist": line - sig})


def bollinger(close: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    mid = sma(close, n)
    sd = close.rolling(n, min_periods=n).std(ddof=0)
    return pd.DataFrame({"mid": mid, "upper": mid + k * sd, "lower": mid - k * sd})


def true_range(df: pd.DataFrame) -> pd.Series:
    prev = df["close"].shift(1)
    return pd.concat([df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()],
                     axis=1).max(axis=1)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    tr = true_range(df)
    tr.iloc[0] = np.nan  # first bar has no previous close; exclude it like most platforms
    return wilder(tr, n)


def annualised_volatility(close: pd.Series, n: int = 20, periods: int = 252) -> pd.Series:
    return np.log(close).diff().rolling(n, min_periods=n).std() * np.sqrt(periods)


def rate_of_change(close: pd.Series, n: int) -> pd.Series:
    return close / close.shift(n) - 1


def compute_all(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of df with the standard indicator set appended."""
    out = df.copy()
    c = out["close"].astype(float)
    out["sma20"], out["sma50"], out["sma200"] = sma(c, 20), sma(c, 50), sma(c, 200)
    out["ema20"] = ema(c, 20)
    out["rsi14"] = rsi(c, 14)
    m = macd(c)
    out["macd"], out["macd_signal"], out["macd_hist"] = m["macd"], m["signal"], m["hist"]
    b = bollinger(c)
    out["bb_upper"], out["bb_lower"] = b["upper"], b["lower"]
    out["atr14"] = atr(out, 14)
    out["vol20"] = annualised_volatility(c, 20)
    out["roc20"], out["roc60"] = rate_of_change(c, 20), rate_of_change(c, 60)
    out["vol_avg20"] = sma(out["volume"].astype(float), 20)
    return out
