"""Alpha Vantage adapter (US equities, some international). Free API key required:
https://www.alphavantage.co/support/#api-key . Free tier is rate limited (low daily quota).

STATUS: implemented but NOT verified against the live API in development (no key available).
"""
from __future__ import annotations

from datetime import date

import httpx
import pandas as pd

from app.core.config import settings
from app.services.market_data.base import PriceSeries, ProviderError, normalise_ohlcv


class AlphaVantageProvider:
    name = "alpha_vantage"
    markets = ("US",)
    base_url = "https://www.alphavantage.co/query"

    def __init__(self, api_key: str | None = None, client: httpx.Client | None = None):
        self.api_key = api_key if api_key is not None else settings.alpha_vantage_api_key
        self.client = client or httpx.Client(timeout=20)

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def fetch_history(self, market: str, symbol: str, start: date | None = None,
                      end: date | None = None) -> PriceSeries:
        if not self.is_configured():
            raise ProviderError("ALPHA_VANTAGE_API_KEY is not set")
        if market.upper() not in self.markets:
            raise ProviderError(f"{self.name} does not support market {market}")
        r = self.client.get(self.base_url, params={
            "function": "TIME_SERIES_DAILY", "symbol": symbol, "outputsize": "full",
            "apikey": self.api_key})
        r.raise_for_status()
        payload = r.json()
        series = payload.get("Time Series (Daily)")
        if not series:
            msg = payload.get("Note") or payload.get("Information") or payload.get("Error Message")
            raise ProviderError(f"Alpha Vantage returned no data: {msg}")
        rows = [{"date": d, "open": v["1. open"], "high": v["2. high"], "low": v["3. low"],
                 "close": v["4. close"], "volume": v["5. volume"]} for d, v in series.items()]
        df = normalise_ohlcv(pd.DataFrame(rows))
        if start:
            df = df[df["date"] >= start]
        if end:
            df = df[df["date"] <= end]
        return PriceSeries("US", symbol.upper(), df.reset_index(drop=True), self.name, "historical")
