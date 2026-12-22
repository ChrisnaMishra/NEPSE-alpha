"""Local financial assistant. Answers only from data retrieved from this app's database and
states when it lacks data. No LLM is used unless one is configured (none by default)."""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Instrument
from app.services.analytics.ml.serve import predict_latest
from app.services.analytics.signals.engine import generate_signal
from app.services.analytics.signals.scanner import scan, snapshot
from app.services.market_data.storage import load_bars, provenance
from app.services.portfolio.service import portfolio_summary

HELP = ("I can answer from stored data: 'strongest momentum', 'technical setups', 'why <SYMBOL>', "
        "'risk of my portfolio', 'compare <SYM1> <SYM2>', 'explain <SYMBOL>'.")


def _symbols(db: Session, text: str) -> list[Instrument]:
    tokens = set(re.findall(r"[A-Za-z0-9\-\.&]+", text.upper()))
    return [i for i in db.scalars(select(Instrument)) if i.symbol in tokens]


def answer(db: Session, question: str, user_id: int, market: str | None = None) -> dict:
    q = question.lower()
    syms = _symbols(db, question)
    sources: list[dict] = []
    if "momentum" in q or "setup" in q or "strong" in q:
        rows = scan(db, market)[:5]
        if not rows:
            return {"answer": "No stored price data to rank. Import data first.", "sources": [], "llm_used": False}
        lines = [f"{r['symbol']} ({r['market']}): 20d {r['roc20']:+.1%}, RSI {r['rsi14']:.0f}, trend {r['trend']} "
                 f"[{r['data_status']}, {r['date']}]" for r in rows if r["roc20"] is not None]
        sources = [{"symbol": r["symbol"], "data_status": r["data_status"], "as_of": r["date"]} for r in rows]
        return {"answer": "Top by 20-day rate of change:\n" + "\n".join(lines), "sources": sources, "llm_used": False}
    if "portfolio" in q or ("risk" in q and not syms):
        p = portfolio_summary(db, user_id)
        if not p["holdings"]:
            return {"answer": "You have no holdings recorded. Add them on the Portfolio page.", "sources": [], "llm_used": False}
        txt = [f"{len(p['holdings'])} holdings."]
        for ccy, t in p["totals_by_currency"].items():
            if t["market_value"] is not None:
                txt.append(f"{ccy}: value {t['market_value']:,.2f}, unrealised P/L {t['unrealized_pnl']:,.2f}")
            if t["unpriced"]:
                txt.append(f"{ccy}: {t['unpriced']} holding(s) have no price data yet, so they are not in the value.")
        if p["risk"]:
            txt.append(f"Annualised volatility {p['risk']['annualized_volatility']:.1%}, 1-day 95% VaR "
                       f"{p['risk']['var_95_1d']:.2%}, largest weight {p['risk']['largest_position_weight']:.0%}.")
        return {"answer": "\n".join(txt), "sources": [], "llm_used": False}
    if "compare" in q and len(syms) >= 2:
        snaps = [snapshot(db, i) for i in syms[:2]]
        if None in snaps:
            return {"answer": "Not enough stored data for one of those symbols.", "sources": [], "llm_used": False}
        keys = ["close", "change_pct", "roc20", "roc60", "rsi14", "volatility", "trend", "pe_ratio", "data_status", "date"]
        lines = [f"{k}: " + " | ".join(f"{s['symbol']}={s[k]}" for s in snaps) for k in keys]
        return {"answer": "\n".join(lines), "sources": [{"symbol": s["symbol"], "as_of": s["date"]} for s in snaps], "llm_used": False}
    if syms:
        inst = syms[0]
        df = load_bars(db, inst)
        prov = provenance(df)
        fund = {"pe_ratio": inst.pe_ratio, "pb_ratio": inst.pb_ratio} if inst.pe_ratio is not None else None
        s = generate_signal(df, inst.market, inst.symbol, inst.name, fund, provenance=prov,
                            ml=predict_latest(db, inst.market, df))
        body = s["explanation"]
        if s["action"] != "NO_SIGNAL":
            body += "\nEvidence: " + "; ".join(sum(s["evidence"].values(), []))
            body += f"\nStop {s['stop_loss']}, targets {s['target_1']}/{s['target_2']}, R:R {s['risk_reward']}."
            body += "\nInvalidated if: " + "; ".join(s["invalidation"])
        return {"answer": body, "sources": [{"symbol": inst.symbol, **prov}], "llm_used": False}
    return {"answer": "I couldn't match that to stored data. " + HELP, "sources": [], "llm_used": False}
