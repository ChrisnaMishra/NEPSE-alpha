"""Signal history ("track record") and outcome evaluation.

Outcomes are computed on read from stored bars, never stored, so they update as new data
arrives and can never drift from the price history.

Evaluation of a record dated t (decided on bar t's close):
* entry  = open of the next bar after t (same convention as backtests and paper fills)
* return after h bars = close of the h-th bar counting the entry bar / entry - 1
* for BUY: did the low touch the stop, or the high reach target 1, first (from the entry bar on)?
  If both happen on the same bar the stop is assumed first (conservative).
* direction "correct": BUY and return > 0, SELL and return < 0. HOLD/NO_SIGNAL are not scored.
* "pending" until enough bars exist.
"""
from __future__ import annotations

from datetime import date

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Instrument, SignalRecord
from app.services.analytics.ml.serve import predict_latest
from app.services.analytics.signals.engine import MIN_BARS, generate_signal
from app.services.market_data.storage import load_bars, provenance

HORIZONS = (5, 20)
KEEP = ["action", "as_of", "close", "entry_zone", "stop_loss", "target_1", "target_2", "model_confidence",
        "confidence_source", "regime", "explanation"]


def _fund(inst: Instrument) -> dict:
    return {k: getattr(inst, k) for k in ("pe_ratio", "pb_ratio", "market_cap") if getattr(inst, k) is not None}


def _store(db: Session, inst: Instrument, sig: dict, source: str) -> str:
    as_of = date.fromisoformat(str(sig["as_of"]))
    payload = {k: sig.get(k) for k in KEEP} | {"source": source,
                                                  "data_status": (sig.get("provenance") or {}).get("data_status"),
                                                  "ml_used": (sig.get("ml_model") or {}).get("status") == "approved"}
    payload["as_of"] = str(as_of)
    existing = db.scalar(select(SignalRecord).where(SignalRecord.instrument_id == inst.id, SignalRecord.as_of == as_of))
    if existing:
        if existing.payload.get("source") == "recorded" and source == "backfill":
            return "kept"  # never overwrite a genuinely recorded signal with a reconstruction
        existing.action, existing.payload = sig["action"], payload
        return "updated"
    db.add(SignalRecord(instrument_id=inst.id, as_of=as_of, action=sig["action"], payload=payload))
    return "created"


def _instruments(db: Session, market: str | None, symbols: list[str] | None):
    q = select(Instrument).where(Instrument.is_index == 0)
    if market:
        q = q.where(Instrument.market == market)
    insts = list(db.scalars(q.order_by(Instrument.market, Instrument.symbol)))
    if symbols:
        want = {s.upper() for s in symbols}
        insts = [i for i in insts if i.symbol in want]
    return insts


def record_current(db: Session, market: str | None = None, symbols: list[str] | None = None) -> dict:
    """Record today's signal (latest bar) for each stock. Re-running the same day updates in place."""
    counts = {"created": 0, "updated": 0, "kept": 0, "skipped": 0}
    for inst in _instruments(db, market, symbols):
        df = load_bars(db, inst)
        if df.empty:
            counts["skipped"] += 1
            continue
        sig = generate_signal(df, inst.market, inst.symbol, inst.name, _fund(inst), stale_after_days=settings.stale_after_days,
                              provenance=provenance(df), ml=predict_latest(db, inst.market, df))
        sig.setdefault("as_of", str(df["date"].iloc[-1]))
        sig["close"] = float(df["close"].iloc[-1])
        counts[_store(db, inst, sig, "recorded")] += 1
    db.commit()
    return counts


def backfill(db: Session, market: str, symbols: list[str] | None = None, bars: int = 250) -> dict:
    """Reconstruct past signals using only data up to each date. Rules only: fundamentals are a
    present-day snapshot and ML models were trained on these dates, so both would leak."""
    counts = {"created": 0, "updated": 0, "kept": 0, "symbols": 0}
    for inst in _instruments(db, market, symbols)[:20]:
        df = load_bars(db, inst)
        if len(df) <= MIN_BARS:
            continue
        counts["symbols"] += 1
        prov = provenance(df)
        for i in range(max(MIN_BARS, len(df) - bars), len(df)):
            part = df.iloc[: i + 1]
            d = part["date"].iloc[-1]
            sig = generate_signal(part, inst.market, inst.symbol, inst.name, None, today=d, provenance=prov)
            sig.setdefault("as_of", str(d))
            sig["close"] = float(part["close"].iloc[-1])
            counts[_store(db, inst, sig, "backfill")] += 1
    db.commit()
    return counts


def evaluate_record(payload: dict, action: str, bars: pd.DataFrame) -> dict:
    """bars: the instrument's bars (date-sorted). Returns outcome fields for one record."""
    as_of = date.fromisoformat(payload["as_of"])
    after = bars[bars["date"] > as_of].reset_index(drop=True)
    out: dict = {"entry_date": None, "entry_price": None, "first_hit": None}
    if after.empty:
        return out | {f"ret_{h}": None for h in HORIZONS} | {"status": "pending"}
    entry = float(after["open"].iat[0])
    out["entry_date"], out["entry_price"] = str(after["date"].iat[0]), round(entry, 4)
    for h in HORIZONS:
        out[f"ret_{h}"] = round(float(after["close"].iat[h - 1]) / entry - 1, 5) if len(after) >= h else None
    stop, tgt = payload.get("stop_loss"), payload.get("target_1")
    if action == "BUY" and stop and tgt:
        for row in after.head(max(HORIZONS)).itertuples(index=False):
            if row.low <= stop:
                out["first_hit"] = "stop"
                break
            if row.high >= tgt:
                out["first_hit"] = "target"
                break
    r = out[f"ret_{HORIZONS[0]}"]
    out["status"] = "pending" if r is None else "evaluated"
    out["correct"] = None if r is None or action not in ("BUY", "SELL") else (r > 0 if action == "BUY" else r < 0)
    return out


def history(db: Session, market: str | None = None, symbol: str | None = None, source: str | None = None,
            limit: int = 2000) -> list[dict]:
    q = select(SignalRecord, Instrument).join(Instrument, SignalRecord.instrument_id == Instrument.id)
    if market:
        q = q.where(Instrument.market == market)
    if symbol:
        q = q.where(Instrument.symbol == symbol.upper())
    rows = db.execute(q.order_by(SignalRecord.as_of.desc(), Instrument.symbol).limit(limit)).all()
    cache: dict[int, pd.DataFrame] = {}
    out = []
    for rec, inst in rows:
        if source and rec.payload.get("source") != source:
            continue
        if inst.id not in cache:
            cache[inst.id] = load_bars(db, inst)
        p = rec.payload
        out.append({"id": rec.id, "market": inst.market, "symbol": inst.symbol, "as_of": str(rec.as_of), "action": rec.action,
                    "source": p.get("source"), "close": p.get("close"), "stop_loss": p.get("stop_loss"),
                    "target_1": p.get("target_1"), "confidence": p.get("model_confidence"),
                    "confidence_source": p.get("confidence_source"), "data_status": p.get("data_status"),
                    **evaluate_record(p, rec.action, cache[inst.id])})
    return out


def _bucket(c: float | None) -> str:
    if c is None:
        return "n/a"
    lo = min(int(c // 20) * 20, 80)
    return f"{lo}-{lo + 20}"


def summarize(rows: list[dict]) -> dict:
    """Track-record statistics. Reported separately for recorded and backfilled signals."""
    def stats(rs: list[dict]) -> dict:
        ev = [r for r in rs if r["status"] == "evaluated"]
        res = {"count": len(rs), "evaluated": len(ev), "pending": len(rs) - len(ev)}
        for h in HORIZONS:
            vals = [r[f"ret_{h}"] for r in ev if r[f"ret_{h}"] is not None]
            res[f"avg_ret_{h}"] = round(sum(vals) / len(vals), 5) if vals else None
        scored = [r for r in ev if r.get("correct") is not None]
        res["hit_rate"] = round(sum(r["correct"] for r in scored) / len(scored), 4) if scored else None
        hits = [r["first_hit"] for r in ev if r["first_hit"]]
        res["target_first"] = hits.count("target")
        res["stop_first"] = hits.count("stop")
        return res

    out = {}
    for src in ("recorded", "backfill"):
        rs = [r for r in rows if r["source"] == src]
        by_action = {a: stats([r for r in rs if r["action"] == a]) for a in ("BUY", "SELL", "HOLD", "NO_SIGNAL")}
        buckets = {}
        for r in rs:
            if r["action"] in ("BUY", "SELL"):
                buckets.setdefault(_bucket(r["confidence"]), []).append(r)
        out[src] = {"by_action": by_action,
                    "by_confidence": {k: stats(v) for k, v in sorted(buckets.items())}}
    out["notes"] = ["Returns are before costs, from next-bar open.",
                    "Backfilled signals are reconstructed with rules only (no fundamentals, no ML) and are hypothetical.",
                    "Hit rate counts BUY with positive and SELL with negative 5-bar return."]
    return out
