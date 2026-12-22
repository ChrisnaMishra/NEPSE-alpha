"""Data quality checks. A signal or paper fill is refused when status == 'fail'."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from app.core.markets import is_trading_day


def _expected_trading_days(market: str, start: date, end: date) -> int:
    n, d = 0, start
    while d <= end:
        n += is_trading_day(market, d)
        d += timedelta(days=1)
    return n


def assess(df: pd.DataFrame, market: str, today: date | None = None, stale_after_days: int = 5,
           min_bars: int = 60) -> dict:
    today = today or date.today()
    issues: list[str] = []
    warnings: list[str] = []
    n = len(df)
    if n == 0:
        return {"status": "fail", "bars": 0, "issues": ["No price data stored"], "warnings": [],
                "last_date": None, "stale": True, "coverage": 0.0}

    future = int((df["date"] > today).sum())
    if future:
        issues.append(f"{future} bars have future dates")

    dupes = int(df["date"].duplicated().sum())
    if dupes:
        issues.append(f"{dupes} duplicate dates")
    bad_ohlc = int(((df["high"] < df[["open", "close"]].max(axis=1)) |
                    (df["low"] > df[["open", "close"]].min(axis=1)) |
                    (df["high"] < df["low"])).sum())
    if bad_ohlc:
        issues.append(f"{bad_ohlc} bars with inconsistent high/low")
    non_pos = int((df[["open", "high", "low", "close"]] <= 0).any(axis=1).sum())
    if non_pos:
        issues.append(f"{non_pos} bars with non-positive prices")
    nulls = int(df[["open", "high", "low", "close"]].isna().any(axis=1).sum())
    if nulls:
        issues.append(f"{nulls} bars with missing OHLC values")
    if n < min_bars:
        issues.append(f"Only {n} bars; at least {min_bars} required for indicators")

    first, last = df["date"].iloc[0], df["date"].iloc[-1]
    expected = _expected_trading_days(market, first, last)
    coverage = round(min(1.0, n / expected), 4) if expected else 0.0
    if coverage < 0.9:
        warnings.append(f"Only {coverage:.0%} of expected trading days present (gaps or unloaded holidays)")

    rets = df["close"].pct_change().abs()
    jumps = int((rets > 0.4).sum())
    if jumps:
        warnings.append(f"{jumps} daily moves >40% (check splits/bonus shares/corporate actions)")
    zero_vol = int((df["volume"] <= 0).sum())
    if zero_vol > n * 0.1:
        warnings.append(f"{zero_vol} bars with zero volume")

    stale = (today - last).days > stale_after_days
    if stale:
        warnings.append(f"Latest bar {last} is older than {stale_after_days} days")

    status = "fail" if issues else ("warn" if warnings else "pass")
    return {"status": status, "bars": n, "issues": issues, "warnings": warnings,
            "first_date": str(first), "last_date": str(last), "stale": stale, "coverage": coverage}
