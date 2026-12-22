"""Causal features and forward-return labels for the ML pipeline.

Features at row t use only bars <= t. The label at row t uses close[t+horizon], so the last
`horizon` rows of each symbol have no label (they are only ever used for prediction).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.services.analytics.indicators.core import compute_all

FEATURES = [
    "ret_1", "ret_5", "ret_20", "ret_60", "rsi14", "macd_hist_pct", "dist_sma20", "dist_sma50",
    "dist_sma200", "vol20", "volume_ratio", "atr_pct", "bb_pos",
]


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Return indicator frame with FEATURES columns appended (same index/order as df)."""
    f = compute_all(df.reset_index(drop=True))
    c = f["close"].astype(float)
    f["ret_1"] = c.pct_change(1)
    f["ret_5"] = c.pct_change(5)
    f["ret_20"] = c.pct_change(20)
    f["ret_60"] = c.pct_change(60)
    f["macd_hist_pct"] = f["macd_hist"] / c
    for n in (20, 50, 200):
        f[f"dist_sma{n}"] = c / f[f"sma{n}"] - 1
    f["volume_ratio"] = f["volume"] / f["vol_avg20"].replace(0, np.nan)
    f["atr_pct"] = f["atr14"] / c
    width = (f["bb_upper"] - f["bb_lower"]).replace(0, np.nan)
    f["bb_pos"] = (c - f["bb_lower"]) / width
    return f


def add_label(f: pd.DataFrame, horizon: int) -> pd.DataFrame:
    f = f.copy()
    fwd = f["close"].shift(-horizon) / f["close"] - 1
    f["fwd_ret"] = fwd
    f["label"] = np.where(fwd.isna(), np.nan, (fwd > 0).astype(float))
    return f


def dataset(frames: dict[str, pd.DataFrame], horizon: int) -> pd.DataFrame:
    """Pool many symbols into one long table: symbol, date, FEATURES, fwd_ret, label (+ raw
    indicator columns kept for the rule baseline). Rows with missing features are dropped."""
    parts = []
    for sym, df in frames.items():
        if len(df) < 80:
            continue
        f = add_label(build_features(df), horizon)
        f["symbol"] = sym
        parts.append(f)
    if not parts:
        return pd.DataFrame(columns=["symbol", "date", *FEATURES, "fwd_ret", "label"])
    out = pd.concat(parts, ignore_index=True)
    out = out.replace([np.inf, -np.inf], np.nan).dropna(subset=FEATURES)
    return out.sort_values(["date", "symbol"]).reset_index(drop=True)
