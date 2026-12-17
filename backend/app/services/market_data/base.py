"""Provider interface. Every provider returns a normalised OHLCV DataFrame plus provenance."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol

import pandas as pd

OHLCV_COLUMNS = ["date", "open", "high", "low", "close", "volume"]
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
    """Lower-case columns, parse dates, coerce numerics, sort, drop exact duplicate dates
    (keeping the last occurrence) and rows without a close."""
    df = df.rename(columns={c: str(c).strip().lower() for c in df.columns})
    aliases = {"timestamp": "date", "time": "date", "vol": "volume", "ltp": "close",
               "closing price": "close", "open price": "open", "high price": "high",
               "low price": "low", "total traded quantity": "volume"}
    df = df.rename(columns={k: v for k, v in aliases.items() if k in df.columns})
    missing = [c for c in ["date", "open", "high", "low", "close"] if c not in df.columns]
    if missing:
        raise ProviderError(f"CSV is missing required columns: {missing}")
    if "volume" not in df.columns:
        df["volume"] = 0.0
    df = df[OHLCV_COLUMNS].copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.date
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", ""), errors="coerce")
    df = df.dropna(subset=["date", "close"])
    df = df.drop_duplicates(subset="date", keep="last").sort_values("date").reset_index(drop=True)
    return df
