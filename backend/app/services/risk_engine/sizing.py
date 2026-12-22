"""Position sizing and risk helpers (Risk Manager role)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd


def position_size(capital: float, risk_fraction: float, entry: float, stop: float,
                  lot: int = 1, max_position_fraction: float = 0.2) -> dict:
    """Fixed-fractional sizing: risk at most `risk_fraction` of capital between entry and stop,
    and never allocate more than `max_position_fraction` of capital to one position."""
    if entry <= 0 or capital <= 0:
        raise ValueError("entry and capital must be positive")
    per_share_risk = abs(entry - stop)
    if per_share_risk == 0:
        raise ValueError("stop must differ from entry")
    by_risk = capital * risk_fraction / per_share_risk
    by_cap = capital * max_position_fraction / entry
    qty = math.floor(min(by_risk, by_cap) / lot) * lot
    return {"quantity": qty, "risk_amount": round(qty * per_share_risk, 2),
            "position_value": round(qty * entry, 2), "binding_constraint": "risk" if by_risk <= by_cap else "max_position"}


def max_drawdown(equity: pd.Series) -> float:
    peak = equity.cummax()
    return float(((equity - peak) / peak).min()) if len(equity) else 0.0


def historical_var(returns: pd.Series, level: float = 0.95) -> float:
    """One-period historical Value-at-Risk as a positive fraction."""
    r = returns.dropna()
    return float(-np.quantile(r, 1 - level)) if len(r) else float("nan")
