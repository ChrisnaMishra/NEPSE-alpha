"""Provider interface. Every provider returns a normalised OHLCV DataFrame plus provenance."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol

import pandas as pd

OHLCV_COLUMNS = ["date", "open", "high", "low", "close", "volume"]
PRICE_COLUMNS = ["open", "high", "low", "close"]
VALID_STATUSES = {"live", "delayed", "historical", "imported", "cached", "simulated"}


class ProviderError(RuntimeError):
    """Raised when a provider cannot deliver data (missing key, network, bad payload)."""


@dataclass
class PriceSeries:
    market: str
    symbol: str
    bars: pd.DataFrame          # columns OHLCV_COLUMNS, date is datetime.date, sorted ascending
    source: str
    data_status: str

    def __post_init__(self) -> None:
        if self.data_status not in VALID_STATUSES:
            raise ValueError(f"invalid data_status {self.data_status}")


class MarketDataProvider(Protocol):
    name: str
    markets: tuple[str, ...]

    def is_configured(self) -> bool: ...

    def fetch_history(self, market: str, symbol: str, start: date | None = None,
                      end: date | None = None) -> PriceSeries: ...


def normalise_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    """Normalise OHLCV without silently choosing between conflicting source rows.

    Exact duplicate rows are harmless and collapsed. Conflicting rows for the same
    session, invalid dates, and incomplete/non-numeric OHLC values are rejected so
    an import cannot silently rewrite history or conceal malformed source data.
    """
    df = df.rename(columns={c: str(c).strip().lower() for c in df.columns})
    aliases = {"timestamp": "date", "time": "date", "vol": "volume", "ltp": "close",
               "closing price": "close", "open price": "open", "high price": "high",
               "low price": "low", "total traded quantity": "volume"}
    df = df.rename(columns={k: v for k, v in aliases.items() if k in df.columns})
    missing = [c for c in ["date", *PRICE_COLUMNS] if c not in df.columns]
    if missing:
        raise ProviderError(f"CSV is missing required columns: {missing}")
    if "volume" not in df.columns:
        df["volume"] = 0.0
    df = df[OHLCV_COLUMNS].copy()
    parsed_dates = pd.to_datetime(df["date"], errors="coerce")
    if parsed_dates.isna().any():
        raise ProviderError(f"{int(parsed_dates.isna().sum())} rows have invalid or missing dates")
    df["date"] = parsed_dates.dt.date
    for c in [*PRICE_COLUMNS, "volume"]:
        df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", "", regex=False), errors="coerce")
    invalid_prices = df[PRICE_COLUMNS].isna().any(axis=1)
    if invalid_prices.any():
        raise ProviderError(f"{int(invalid_prices.sum())} rows have missing or non-numeric OHLC values")
    invalid_volume = df["volume"].isna() | (df["volume"] < 0)
    if invalid_volume.any():
        raise ProviderError(f"{int(invalid_volume.sum())} rows have invalid volume values")

    duplicate_rows = df[df.duplicated(subset="date", keep=False)]
    if not duplicate_rows.empty:
        conflicts = duplicate_rows.groupby("date", sort=False)[OHLCV_COLUMNS[1:]].nunique(dropna=False).gt(1).any(axis=1)
        if conflicts.any():
            dates = ", ".join(str(d) for d in conflicts[conflicts].index[:5])
            raise ProviderError(f"Conflicting OHLCV rows for duplicate session dates: {dates}")
        df = df.drop_duplicates(subset=OHLCV_COLUMNS, keep="first")
    return df.sort_values("date").reset_index(drop=True)
