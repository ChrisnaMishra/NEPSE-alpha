"""Multi-symbol CSV import: one file holding many symbols (e.g. a daily exchange bhavcopy).

Supported layouts (auto-detected from headers):
* generic     : symbol,date,open,high,low,close[,volume]
* nse_legacy  : NSE equity bhavcopy (SYMBOL, SERIES, OPEN, HIGH, LOW, CLOSE, TOTTRDQTY, TIMESTAMP)
* nse_udiff   : NSE UDiFF bhavcopy (TckrSymb, SctySrs, OpnPric, HghPric, LwPric, ClsPric, TtlTradgVol, TradDt)
* nepse_price : NEPSE-style daily price export (Symbol, Business Date, Open Price, High Price,
                Low Price, Close Price, Total Traded Quantity). Column names vary between sources;
                if detection fails, rename columns to the generic layout.
For NSE files only the equity series (EQ, BE) are imported.
"""
from __future__ import annotations

import io

import pandas as pd
from sqlalchemy.orm import Session

from app.services.market_data.base import PriceSeries, ProviderError, normalise_ohlcv
from app.services.market_data.storage import upsert_series

LAYOUTS: dict[str, dict[str, str]] = {
    "nse_udiff": {"tckrsymb": "symbol", "sctysrs": "series", "opnpric": "open", "hghpric": "high",
                  "lwpric": "low", "clspric": "close", "ttltradgvol": "volume", "traddt": "date"},
    "nse_legacy": {"symbol": "symbol", "series": "series", "open": "open", "high": "high", "low": "low",
                   "close": "close", "tottrdqty": "volume", "timestamp": "date"},
    "nepse_price": {"symbol": "symbol", "business date": "date", "open price": "open", "high price": "high",
                    "low price": "low", "close price": "close", "total traded quantity": "volume"},
    "generic": {"symbol": "symbol", "date": "date", "open": "open", "high": "high", "low": "low",
                "close": "close", "volume": "volume"},
}
REQUIRED = {"symbol", "date", "open", "high", "low", "close"}
EQUITY_SERIES = {"EQ", "BE"}
MAX_SYMBOLS = 5000


def detect_layout(columns: list[str]) -> str:
    cols = {c.strip().lower() for c in columns}
    for name, mapping in LAYOUTS.items():
        needed = {k for k, v in mapping.items() if v in REQUIRED}
        if needed <= cols:
            return name
    raise ProviderError("Unrecognised CSV layout. Use: symbol,date,open,high,low,close,volume")


def parse_bulk(content: bytes | str, layout: str = "auto") -> tuple[str, dict[str, pd.DataFrame]]:
    text = content.decode("utf-8-sig") if isinstance(content, bytes) else content
    df = pd.read_csv(io.StringIO(text), skipinitialspace=True)
    df.columns = [str(c).strip().lower() for c in df.columns]
    layout = detect_layout(list(df.columns)) if layout == "auto" else layout
    if layout not in LAYOUTS:
        raise ProviderError(f"Unknown layout {layout}")
    mapping = {k: v for k, v in LAYOUTS[layout].items() if k in df.columns}
    df = df[list(mapping)].rename(columns=mapping)
    if "series" in df.columns:
        df = df[df["series"].astype(str).str.strip().str.upper().isin(EQUITY_SERIES)]
    df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
    df = df[df["symbol"].str.fullmatch(r"[A-Z0-9\-\.&_]{1,32}")]
    groups = {sym: normalise_ohlcv(g.drop(columns=["symbol"] + (["series"] if "series" in g else [])))
              for sym, g in df.groupby("symbol")}
    if len(groups) > MAX_SYMBOLS:
        raise ProviderError(f"File has {len(groups)} symbols; limit is {MAX_SYMBOLS}")
    return layout, groups


def import_bulk(db: Session, market: str, content: bytes | str, layout: str = "auto",
                source_label: str = "bulk_csv") -> dict:
    layout, groups = parse_bulk(content, layout)
    inserted = updated = 0
    for sym, bars in groups.items():
        if bars.empty:
            continue
        r = upsert_series(db, PriceSeries(market.upper(), sym, bars, source_label, "imported"))
        inserted += r["inserted"]
        updated += r["updated"]
    return {"layout": layout, "symbols": len(groups), "inserted": inserted, "updated": updated,
            "data_status": "imported"}
