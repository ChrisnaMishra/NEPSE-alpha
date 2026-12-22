"""Phase 4 endpoints: signal history, alerts, reports and CSV exports."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.deps import require_instrument
from app.api.routes import SYMBOL_PATTERN, MarketCode
from app.core.security import require_admin, require_user
from app.database.session import get_db
from app.models import AlertEvent, AlertRule, Holding, Instrument, PaperAccount, PaperOrder, User
from app.services.analytics.reports.daily import daily_report, render_html, to_csv
from app.services.tracking.alerts import KINDS, NEEDS_THRESHOLD, evaluate_all
from app.services.tracking.history import backfill, history, record_current, summarize

router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])


def _csv(text: str, name: str) -> Response:
    return Response(text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


# ---------- signal history ----------
class RecordRequest(BaseModel):
    market: MarketCode | None = None
    symbols: list[str] = Field(default_factory=list, max_length=500)


class BackfillRequest(BaseModel):
    market: MarketCode
    symbols: list[str] = Field(default_factory=list, max_length=20)
    bars: int = Field(250, ge=5, le=750)


@router.post("/history/record", dependencies=[Depends(require_admin)])
def history_record(req: RecordRequest, db: Session = Depends(get_db)):
    return record_current(db, req.market, req.symbols or None)


@router.post("/history/backfill", dependencies=[Depends(require_admin)])
def history_backfill(req: BackfillRequest, db: Session = Depends(get_db)):
    return backfill(db, req.market, req.symbols or None, req.bars)


@router.get("/history/signals")
def history_signals(market: MarketCode | None = None, symbol: str | None = None,
                    source: str | None = None, limit: int = 500, db: Session = Depends(get_db)):
    rows = history(db, market, symbol, source, limit=min(max(limit, 1), 5000))
    return {"rows": rows, "summary": summarize(rows)}


# ---------- alerts ----------
class AlertRuleIn(BaseModel):
    market: MarketCode
    symbol: str = Field(pattern=SYMBOL_PATTERN)
    kind: str
    threshold: float | None = None
    note: str | None = Field(None, max_length=200)

    @model_validator(mode="after")
    def check(self):
        if self.kind not in KINDS:
            raise ValueError(f"kind must be one of {sorted(KINDS)}")
        if self.kind in NEEDS_THRESHOLD and self.threshold is None:
            raise ValueError("threshold is required for this alert kind")
        if self.kind in ("rsi_above", "rsi_below") and not 0 <= self.threshold <= 100:
            raise ValueError("RSI threshold must be 0-100")
        if self.kind in ("price_above", "price_below", "move_abs_pct") and self.threshold <= 0:
            raise ValueError("threshold must be positive")
        return self


def _rule(r: AlertRule) -> dict:
    return {"id": r.id, "market": r.instrument.market, "symbol": r.instrument.symbol, "kind": r.kind,
            "description": KINDS[r.kind], "threshold": r.threshold, "note": r.note, "active": bool(r.active),
            "created_at": r.created_at.isoformat()}


@router.get("/alerts/kinds")
def alert_kinds():
    return {k: {"description": v, "needs_threshold": k in NEEDS_THRESHOLD} for k, v in KINDS.items()}


@router.get("/alerts/rules")
def alert_rules(user: User = Depends(require_user), db: Session = Depends(get_db)):
    return [_rule(r) for r in db.scalars(select(AlertRule).where(AlertRule.user_id == user.id).order_by(AlertRule.id.desc()))]


@router.post("/alerts/rules", status_code=201)
def alert_rule_create(body: AlertRuleIn, user: User = Depends(require_user), db: Session = Depends(get_db)):
    inst = require_instrument(db, body.market, body.symbol)
    r = AlertRule(user_id=user.id, instrument_id=inst.id, kind=body.kind,
                  threshold=None if body.kind not in NEEDS_THRESHOLD else body.threshold, note=body.note)
    db.add(r)
    db.commit()
    evaluate_all(db, {inst.id}, user_id=user.id)
    return _rule(r)


class RuleToggle(BaseModel):
    active: bool


@router.patch("/alerts/rules/{rule_id}")
def alert_rule_toggle(rule_id: int, body: RuleToggle, user: User = Depends(require_user), db: Session = Depends(get_db)):
    r = db.scalar(select(AlertRule).where(AlertRule.id == rule_id, AlertRule.user_id == user.id))
    if r is None:
        raise HTTPException(404, "Rule not found")
    r.active = int(body.active)
    db.commit()
    return _rule(r)


@router.delete("/alerts/rules/{rule_id}", status_code=204)
def alert_rule_delete(rule_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)):
    r = db.scalar(select(AlertRule).where(AlertRule.id == rule_id, AlertRule.user_id == user.id))
    if r is None:
        raise HTTPException(404, "Rule not found")
    db.delete(r)
    db.commit()


def _events(db: Session, user_id: int, unread_only: bool = False, limit: int = 200) -> list[dict]:
    q = (select(AlertEvent, AlertRule, Instrument).join(AlertRule, AlertEvent.rule_id == AlertRule.id)
         .join(Instrument, AlertRule.instrument_id == Instrument.id).where(AlertRule.user_id == user_id))
    if unread_only:
        q = q.where(AlertEvent.read == 0)
    rows = db.execute(q.order_by(AlertEvent.id.desc()).limit(limit)).all()
    return [{"id": e.id, "rule_id": r.id, "market": i.market, "symbol": i.symbol, "kind": r.kind, "bar_date": str(e.bar_date),
             "message": e.message, "value": e.value, "data_status": e.data_status, "read": bool(e.read),
             "created_at": e.created_at.isoformat()} for e, r, i in rows]


@router.get("/alerts/events")
def alert_events(unread_only: bool = False, limit: int = 200, user: User = Depends(require_user), db: Session = Depends(get_db)):
    count = db.scalar(select(func.count()).select_from(AlertEvent).join(AlertRule).where(AlertRule.user_id == user.id, AlertEvent.read == 0))
    return {"unread": count, "events": _events(db, user.id, unread_only, min(max(limit, 1), 1000))}


@router.post("/alerts/events/read")
def alert_events_read(user: User = Depends(require_user), db: Session = Depends(get_db)):
    owned_events = select(AlertEvent.id).join(AlertRule).where(AlertRule.user_id == user.id)
    db.execute(update(AlertEvent).where(AlertEvent.id.in_(owned_events), AlertEvent.read == 0).values(read=1))
    db.commit()
    return {"ok": True}


@router.post("/alerts/evaluate")
def alert_evaluate(user: User = Depends(require_user), db: Session = Depends(get_db)):
    return evaluate_all(db, user_id=user.id)


# ---------- reports ----------
# registered before the JSON route so "US.html" is not parsed as a market code
@router.get("/reports/daily/{market}.html", response_class=HTMLResponse)
def report_daily_html(market: MarketCode, user: User = Depends(require_user), db: Session = Depends(get_db)):
    return HTMLResponse(render_html(daily_report(db, market, user.id)),
                        headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
                                 "Cache-Control": "no-store"})


@router.get("/reports/daily/{market}")
def report_daily(market: MarketCode, user: User = Depends(require_user), db: Session = Depends(get_db)):
    return daily_report(db, market, user.id)


# ---------- CSV exports ----------
@router.get("/export/signal-history.csv")
def export_history(market: MarketCode | None = None, db: Session = Depends(get_db)):
    rows = history(db, market, limit=20000)
    return _csv(to_csv(rows), f"signal-history-{market or 'all'}-{date.today()}.csv")


@router.get("/export/paper-orders.csv")
def export_paper_orders(account_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)):
    acct = db.scalar(select(PaperAccount).where(PaperAccount.id == account_id, PaperAccount.user_id == user.id))
    if acct is None:
        raise HTTPException(404, "Account not found")
    rows = [{"order_id": o.id, "created_at": o.created_at.isoformat(), "symbol": o.instrument.symbol, "side": o.side,
             "quantity": o.quantity, "fill_price": o.fill_price, "fees": o.fees, "fill_type": o.fill_type,
             "price_bar_date": str(o.price_bar_date), "price_source": o.price_source, "price_data_status": o.price_data_status}
            for o in db.scalars(select(PaperOrder).where(PaperOrder.account_id == account_id).order_by(PaperOrder.id))]
    cols = ["order_id", "created_at", "symbol", "side", "quantity", "fill_price", "fees", "fill_type", "price_bar_date",
            "price_source", "price_data_status"]
    return _csv(to_csv(rows, cols), f"paper-orders-{account_id}.csv")


@router.get("/export/holdings.csv")
def export_holdings(user: User = Depends(require_user), db: Session = Depends(get_db)):
    rows = [{"market": h.instrument.market, "symbol": h.instrument.symbol, "quantity": h.quantity, "avg_price": h.avg_price}
            for h in db.scalars(select(Holding).where(Holding.user_id == user.id))]
    return _csv(to_csv(rows, ["market", "symbol", "quantity", "avg_price"]), "holdings.csv")


@router.get("/export/alerts.csv")
def export_alerts(user: User = Depends(require_user), db: Session = Depends(get_db)):
    rows = _events(db, user.id, limit=10000)
    return _csv(to_csv(rows, ["id", "market", "symbol", "kind", "bar_date", "message", "value", "data_status", "created_at"]),
                "alerts.csv")
