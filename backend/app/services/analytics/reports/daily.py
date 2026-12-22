"""Daily market report built only from stored data, plus CSV/HTML rendering helpers."""
from __future__ import annotations

import csv
import html
import io
from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import REAL_TRADING_ENABLED, settings
from app.core.markets import MARKETS
from app.models import AlertEvent, AlertRule, Instrument, PaperAccount
from app.services.analytics.ml.serve import predict_latest
from app.services.analytics.signals.engine import generate_signal
from app.services.analytics.signals.scanner import scan
from app.services.market_data.storage import load_bars, provenance
from app.services.paper_trading.engine import account_summary
from app.services.tracking.history import history, summarize


def daily_report(db: Session, market: str, user_id: int | None = None) -> dict:
    """Alerts and paper accounts are personal: only `user_id`'s are included, and none without one."""
    snaps = scan(db, market, include_indices=True)
    stocks = [s for s in snaps if not s["is_index"]]
    indices = [s for s in snaps if s["is_index"]]
    latest = max((s["date"] for s in snaps), default=None)
    movers = sorted([s for s in stocks if s["change_pct"] is not None], key=lambda s: s["change_pct"])
    sigs = []
    for inst in db.scalars(select(Instrument).where(Instrument.market == market, Instrument.is_index == 0)):
        df = load_bars(db, inst)
        if df.empty:
            continue
        s = generate_signal(df, market, inst.symbol, inst.name, stale_after_days=settings.stale_after_days,
                            provenance=provenance(df), ml=predict_latest(db, market, df))
        sigs.append({"symbol": inst.symbol, "action": s["action"], "confidence": s.get("model_confidence"),
                     "confidence_source": s.get("confidence_source"), "stop_loss": s.get("stop_loss"),
                     "target_1": s.get("target_1"), "explanation": (s.get("explanation") or "")[:240]})
    events = db.execute(select(AlertEvent, AlertRule, Instrument).join(AlertRule, AlertEvent.rule_id == AlertRule.id)
                        .join(Instrument, AlertRule.instrument_id == Instrument.id)
                        .where(Instrument.market == market, AlertRule.user_id == user_id).order_by(AlertEvent.id.desc()).limit(20)).all()
    accounts = [account_summary(db, a) for a in db.scalars(
        select(PaperAccount).where(PaperAccount.market == market, PaperAccount.user_id == user_id))]
    track = summarize(history(db, market=market))
    return {
        "market": market, "market_name": MARKETS[market].name, "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "latest_bar_date": latest, "data_status_counts": dict(Counter(s["data_status"] for s in snaps)),
        "instruments": len(stocks),
        "indices": [{"symbol": s["symbol"], "close": s["close"], "change_pct": s["change_pct"], "date": s["date"],
                     "data_status": s["data_status"]} for s in indices],
        "gainers": [_m(s) for s in movers[::-1][:5] if s["change_pct"] > 0],
        "losers": [_m(s) for s in movers[:5] if s["change_pct"] < 0],
        "signal_counts": dict(Counter(s["action"] for s in sigs)),
        "signals": sorted([s for s in sigs if s["action"] in ("BUY", "SELL")], key=lambda s: -(s["confidence"] or 0)),
        "alerts": [{"symbol": i.symbol, "bar_date": str(e.bar_date), "message": e.message, "data_status": e.data_status}
                   for e, _, i in events],
        "paper_accounts": [{k: a[k] for k in ("name", "equity", "cash", "total_return", "realized_pnl", "unrealized_pnl")}
                           for a in accounts],
        "track_record": {src: track[src]["by_action"] for src in ("recorded", "backfill")},
        "disclaimer": "Generated from stored end-of-day data only; no live prices. Educational analysis, "
                      "not investment advice. Paper trading only; real-money execution "
                      + ("ENABLED" if REAL_TRADING_ENABLED else "disabled") + ".",
    }


def _m(s: dict) -> dict:
    return {"symbol": s["symbol"], "close": s["close"], "change_pct": s["change_pct"], "data_status": s["data_status"]}


# ---------- CSV ----------
_DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def _cell(v):
    """Neutralise spreadsheet formula injection in text cells (numbers are left as numbers)."""
    if isinstance(v, str) and v.startswith(_DANGEROUS):
        return "'" + v
    return v


def to_csv(rows: list[dict], columns: list[str] | None = None) -> str:
    columns = columns or (list(rows[0]) if rows else [])
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(columns)
    for r in rows:
        w.writerow([_cell("" if r.get(c) is None else r.get(c)) for c in columns])
    return buf.getvalue()


# ---------- printable HTML ----------
def _pct(v):
    return "—" if v is None else f"{v * 100:+.2f}%"


def _num(v, d=2):
    return "—" if v is None else f"{v:,.{d}f}"


def _table(head: list[str], rows: list[list]) -> str:
    e = html.escape
    if not rows:
        return '<p class="muted">None.</p>'
    th = "".join(f"<th>{e(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>"


def render_html(r: dict) -> str:
    e = html.escape
    tr = r["track_record"]
    track_rows = [[src, a, v["count"], v["evaluated"], _pct(v["hit_rate"]).lstrip("+") if v["hit_rate"] is not None else "—",
                   _pct(v["avg_ret_5"]), _pct(v["avg_ret_20"])]
                  for src in ("recorded", "backfill") for a, v in tr[src].items() if v["count"]]
    movers_head = ["Symbol", "Close", "Change", "Data"]

    def movers(rows):
        return [[m["symbol"], _num(m["close"]), _pct(m["change_pct"]), m["data_status"]] for m in rows]

    indices = [[i["symbol"], _num(i["close"]), _pct(i["change_pct"]), i["date"], i["data_status"]] for i in r["indices"]]
    signals = [[s["symbol"], s["action"], _num(s["confidence"], 1), s["confidence_source"], _num(s["stop_loss"]),
                _num(s["target_1"]), s["explanation"]] for s in r["signals"]]
    alerts = [[a["symbol"], a["bar_date"], a["message"], a["data_status"]] for a in r["alerts"]]
    accounts = [[a["name"], _num(a["equity"]), _num(a["cash"]), _pct(a["total_return"]), _num(a["realized_pnl"]),
                 _num(a["unrealized_pnl"])] for a in r["paper_accounts"]]
    status = ", ".join(f"{k} {v}" for k, v in r["data_status_counts"].items()) or "no data"
    counts = ", ".join(f"{k}: {v}" for k, v in sorted(r["signal_counts"].items())) or "none"
    parts = [
        f"<h1>{e(r['market_name'])} — daily report</h1>",
        f"<p class='muted'>Latest stored bar: <b>{e(str(r['latest_bar_date']))}</b> · generated {e(r['generated_at'])} UTC · "
        f"data status: {e(status)}</p>",
        f"<p class='warn'>{e(r['disclaimer'])}</p>",
        "<h2>Indices</h2>", _table(["Index", "Close", "Change", "Date", "Data"], indices),
        "<h2>Top gainers</h2>", _table(movers_head, movers(r["gainers"])),
        "<h2>Top losers</h2>", _table(movers_head, movers(r["losers"])),
        "<h2>Signals</h2>", f"<p>{e(counts)}</p>",
        _table(["Symbol", "Action", "Confidence", "Source", "Stop", "Target 1", "Why"], signals),
        "<h2>Recent alerts</h2>", _table(["Symbol", "Bar date", "Message", "Data"], alerts),
        "<h2>Paper accounts (simulated)</h2>",
        _table(["Account", "Equity", "Cash", "Return", "Realized", "Unrealized"], accounts),
        "<h2>Signal track record</h2>",
        _table(["Source", "Action", "Signals", "Evaluated", "Hit rate", "Avg 5-bar", "Avg 20-bar"], track_rows),
        "<p class='muted'>Track-record returns are before costs, measured from the next bar's open. "
        "Backfilled signals are hypothetical reconstructions.</p>",
    ]
    css = ("body{font:13px/1.45 system-ui,sans-serif;color:#111;max-width:980px;margin:24px auto;padding:0 16px}"
           "h1{font-size:20px}h2{font-size:15px;margin-top:22px;border-bottom:1px solid #ccc;padding-bottom:3px}"
           "table{border-collapse:collapse;width:100%}th,td{border:1px solid #ddd;padding:3px 6px;text-align:left;vertical-align:top}"
           "th{background:#f3f4f6}.muted{color:#666}.warn{background:#fff7e6;border:1px solid #f0c36d;padding:6px}"
           "@media print{body{margin:0}}")
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>{e(r['market_name'])} daily report "
            f"{e(str(r['latest_bar_date']))}</title><style>{css}</style></head><body>{''.join(parts)}</body></html>")
