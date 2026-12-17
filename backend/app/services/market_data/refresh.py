"""End-of-day refresh from Alpha Vantage (US). Stops early when the free quota is hit."""
from __future__ import annotations

import time

from sqlalchemy.orm import Session

from app.services.market_data.alpha_vantage import AlphaVantageProvider
from app.services.market_data.base import ProviderError
from app.services.market_data.storage import upsert_series

MAX_SYMBOLS_PER_RUN = 25  # Alpha Vantage free tier daily quota


def refresh_us(db: Session, symbols: list[str], provider: AlphaVantageProvider | None = None,
               pause_seconds: float = 0.0) -> dict:
    provider = provider or AlphaVantageProvider()
    if not provider.is_configured():
        raise ProviderError("ALPHA_VANTAGE_API_KEY is not set")
    done, failed = [], []
    for i, sym in enumerate(symbols[:MAX_SYMBOLS_PER_RUN]):
        try:
            series = provider.fetch_history("US", sym)
            r = upsert_series(db, series)
            done.append({"symbol": sym, "inserted": r["inserted"], "updated": r["updated"]})
        except ProviderError as exc:
            failed.append({"symbol": sym, "error": str(exc)})
            if "frequency" in str(exc).lower() or "rate limit" in str(exc).lower() or "premium" in str(exc).lower():
                break  # quota reached; further calls would fail too
        except Exception as exc:  # network errors
            failed.append({"symbol": sym, "error": type(exc).__name__})
        if pause_seconds and i < len(symbols) - 1:
            time.sleep(pause_seconds)
    skipped = symbols[MAX_SYMBOLS_PER_RUN:]
    return {"refreshed": done, "failed": failed, "skipped_over_quota": skipped}
