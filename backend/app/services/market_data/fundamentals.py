"""Fundamentals import (CSV): symbol, pe_ratio, pb_ratio, market_cap, sector, name.
Updates existing instruments only; unknown symbols are reported, not created."""
from __future__ import annotations

import io

import pandas as pd
from sqlalchemy.orm import Session

from app.services.market_data.storage import find_instrument

NUMERIC = ["pe_ratio", "pb_ratio", "market_cap"]
TEXT = ["sector", "name"]


def import_fundamentals(db: Session, market: str, content: bytes | str, source: str) -> dict:
    text = content.decode("utf-8-sig") if isinstance(content, bytes) else content
    df = pd.read_csv(io.StringIO(text))
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    if "symbol" not in df.columns or not (set(NUMERIC + TEXT) & set(df.columns)):
        raise ValueError("CSV needs 'symbol' plus at least one of: " + ", ".join(NUMERIC + TEXT))
    for c in NUMERIC:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", ""), errors="coerce")
    updated, unknown = 0, []
    for row in df.to_dict("records"):
        inst = find_instrument(db, market, str(row["symbol"]).strip())
        if inst is None:
            unknown.append(str(row["symbol"]))
            continue
        for c in NUMERIC:
            if c in row and pd.notna(row[c]):
                setattr(inst, c, float(row[c]))
        for c in TEXT:
            if c in row and pd.notna(row[c]) and str(row[c]).strip():
                setattr(inst, c, str(row[c]).strip()[:200])
        inst.fundamentals_source = source[:100]
        updated += 1
    db.commit()
    return {"updated": updated, "unknown_symbols": unknown[:50], "unknown_count": len(unknown)}
