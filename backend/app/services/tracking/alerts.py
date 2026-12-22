"""In-app alerts evaluated on the latest STORED bar of each instrument.

Alerts never fetch data themselves and never claim intraday prices: each event records the bar
date and the data status (historical/imported/simulated...) it was evaluated on. One event per
rule per bar, so evaluating repeatedly is safe. Delivery is in-app only (no email/SMS).
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import AlertEvent, AlertRule
from app.services.analytics.indicators.core import rsi
from app.services.analytics.signals.engine import generate_signal
from app.services.market_data.storage import load_bars

KINDS = {
    "price_above": "Close rises above threshold",
    "price_below": "Close falls below threshold",
    "rsi_above": "RSI(14) above threshold",
    "rsi_below": "RSI(14) below threshold",
    "move_abs_pct": "Daily move of at least threshold % (either direction)",
    "signal_buy": "Signal engine says BUY",
    "signal_sell": "Signal engine says SELL",
}
NEEDS_THRESHOLD = {"price_above", "price_below", "rsi_above", "rsi_below", "move_abs_pct"}


def check(rule: AlertRule, df) -> tuple[bool, float | None, str]:
    """Pure rule check on a bars frame. Returns (triggered, value, message)."""
    if df.empty:
        return False, None, "no data"
    close = float(df["close"].iloc[-1])
    sym, t, k = rule.instrument.symbol, rule.threshold, rule.kind
    if k == "price_above":
        return close > t, close, f"{sym} closed at {close:,.2f}, above {t:,.2f}"
    if k == "price_below":
        return close < t, close, f"{sym} closed at {close:,.2f}, below {t:,.2f}"
    if k in ("rsi_above", "rsi_below"):
        if len(df) < 15:
            return False, None, "not enough bars for RSI"
        v = float(rsi(df["close"], 14).iloc[-1])
        hit = v > t if k == "rsi_above" else v < t
        return hit, round(v, 2), f"{sym} RSI(14) {v:.1f} {'above' if k == 'rsi_above' else 'below'} {t:g}"
    if k == "move_abs_pct":
        if len(df) < 2:
            return False, None, "not enough bars"
        mv = (close / float(df["close"].iloc[-2]) - 1) * 100
        return abs(mv) >= t, round(mv, 3), f"{sym} moved {mv:+.2f}% on the day (threshold {t:g}%)"
    if k in ("signal_buy", "signal_sell"):
        sig = generate_signal(df, rule.instrument.market, sym, stale_after_days=settings.stale_after_days)
        want = "BUY" if k == "signal_buy" else "SELL"
        return sig["action"] == want, None, f"{sym} signal is {sig['action']} (confidence {sig.get('model_confidence')})"
    raise ValueError(f"Unknown alert kind {k}")


def evaluate_all(db: Session, instrument_ids: set[int] | None = None, user_id: int | None = None) -> dict:
    query = select(AlertRule).where(AlertRule.active == 1)
    if user_id is not None:
        query = query.where(AlertRule.user_id == user_id)
    rules = db.scalars(query).all()
    created = checked = 0
    frames = {}
    for rule in rules:
        if instrument_ids is not None and rule.instrument_id not in instrument_ids:
            continue
        if rule.instrument_id not in frames:
            frames[rule.instrument_id] = load_bars(db, rule.instrument)
        df = frames[rule.instrument_id]
        checked += 1
        hit, value, msg = check(rule, df)
        if not hit:
            continue
        bar_date = df["date"].iloc[-1]
        exists = db.scalar(select(AlertEvent.id).where(AlertEvent.rule_id == rule.id, AlertEvent.bar_date == bar_date))
        if exists:
            continue
        db.add(AlertEvent(rule_id=rule.id, bar_date=bar_date, message=msg[:300], value=value,
                          data_status=str(df["data_status"].iloc[-1])))
        try:
            db.flush()
            created += 1
        except IntegrityError:  # concurrent evaluation created it first
            db.rollback()
    db.commit()
    return {"rules_checked": checked, "events_created": created}
