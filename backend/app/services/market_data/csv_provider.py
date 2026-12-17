"""CSV import: the universal fallback for markets without a free authorised API
(NEPSE and NSE/BSE in particular). The user is responsible for the CSV's provenance."""
from __future__ import annotations

import io

import pandas as pd

from app.services.market_data.base import PriceSeries, normalise_ohlcv


def parse_csv(content: bytes | str, market: str, symbol: str, source_label: str = "csv_import") -> PriceSeries:
    text = content.decode("utf-8-sig") if isinstance(content, bytes) else content
    df = pd.read_csv(io.StringIO(text))
    return PriceSeries(market.upper(), symbol.upper(), normalise_ohlcv(df), source_label, "imported")
