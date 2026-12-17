"""Which providers exist per market, and whether they are usable right now."""
from __future__ import annotations

from app.services.market_data.alpha_vantage import AlphaVantageProvider

PROVIDER_STATUS_NOTES = {
    "NP": "No free authorised NEPSE API identified. Use CSV import (e.g. exports from your broker/TMS).",
    "IN": "NSE/BSE have no free public API for programmatic use. Use CSV import (e.g. bhavcopy files you download).",
    "US": "Alpha Vantage (free key) supported; CSV import also available.",
}


def provider_status() -> list[dict]:
    av = AlphaVantageProvider()
    return [
        {"market": "NP", "provider": "csv_import", "configured": True, "note": PROVIDER_STATUS_NOTES["NP"]},
        {"market": "IN", "provider": "csv_import", "configured": True, "note": PROVIDER_STATUS_NOTES["IN"]},
        {"market": "US", "provider": "csv_import", "configured": True, "note": "Always available."},
        {"market": "US", "provider": av.name, "configured": av.is_configured(),
         "note": "Set ALPHA_VANTAGE_API_KEY in .env" if not av.is_configured() else "Key present (not live-verified)."},
    ]
