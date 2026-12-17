"""All REST endpoints. Routers stay thin; logic lives in app/services."""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import fundamentals_of, require_instrument
from app.core.config import REAL_TRADING_ENABLED, settings
from app.core.fees import MIN_LOT, FlatBpsFeeModel, fee_model_for
from app.core.markets import MARKETS, market_session
from app.database.session import get_db
from app.models import Holding, Instrument, PaperAccount, PaperOrder, WatchlistItem
from app.services.ai_agents.assistant import answer
from app.services.ai_agents.team import run_team
from app.services.backtesting.engine import BacktestConfig, run_backtest
from app.services.backtesting.strategies import STRATEGIES
from app.services.market_data.base import ProviderError
from app.services.market_data.csv_provider import parse_csv
from app.services.market_data.quality import assess
from app.services.market_data.registry import provider_status
from app.services.market_data.storage import load_bars, provenance, upsert_series
from app.services.paper_trading.engine import OrderRejected, account_summary, create_account, place_order
from app.services.portfolio.service import portfolio_summary
from app.services.signals.engine import generate_signal
from app.services.signals.scanner import scan, snapshot

router = APIRouter(prefix="/api")
MarketCode = Literal["NP", "IN", "US"]
SYMBOL_PATTERN = r"^[A-Za-z0-9\-\.&_]{1,32}$"


# ---------- health ----------
@router.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name, "real_trading_enabled": REAL_TRADING_ENABLED}


@router.get("/health/ready")
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - exercised only when DB is down
        raise HTTPException(503, f"database unavailable: {type(exc).__name__}") from exc
    return {"status": "ready", "database": "ok", "providers": provider_status()}


# ---------- markets & data ----------
@router.get("/markets")
def markets(db: Session = Depends(get_db)):
    out = []
    for code, m in MARKETS.items():
        indices = []
        for name in m.indices:
            inst = db.scalar(select(Instrument).where(Instrument.market == code, Instrument.is_index == 1,
                                                      Instrument.name == name))
            snap = snapshot(db, inst) if inst else None
            indices.append({"name": name, "symbol": inst.symbol if inst else None, "snapshot": snap,
                            "status": "ok" if snap else "no_data"})
        count = db.query(Instrument).filter(Instrument.market == code, Instrument.is_index == 0).count()
        out.append({**market_session(code), "currency": m.currency, "exchanges": m.exchanges,
                    "indices": indices, "instrument_count": count})
    return out


@router.get("/providers")
def providers():
    return provider_status()


@router.get("/instruments")
def instruments(market: MarketCode | None = None, db: Session = Depends(get_db)):
    q = select(Instrument).order_by(Instrument.market, Instrument.symbol)
    if market:
        q = q.where(Instrument.market == market)
    return [{"id": i.id, "market": i.market, "symbol": i.symbol, "name": i.name, "sector": i.sector,
             "exchange": i.exchange, "currency": i.currency, "is_index": bool(i.is_index)} for i in db.scalars(q)]


@router.get("/prices/{market}/{symbol}")
def prices(market: MarketCode, symbol: str, limit: int = 500, db: Session = Depends(get_db)):
    inst = require_instrument(db, market, symbol)
    df = load_bars(db, inst).tail(max(1, min(limit, 5000)))
    return {"symbol": inst.symbol, "market": inst.market, "provenance": provenance(df),
            "bars": [{"date": str(r.date), "open": r.open, "high": r.high, "low": r.low, "close": r.close,
                      "volume": r.volume, "data_status": r.data_status} for r in df.itertuples()]}


@router.get("/data-quality/{market}/{symbol}")
def data_quality(market: MarketCode, symbol: str, db: Session = Depends(get_db)):
    inst = require_instrument(db, market, symbol)
    df = load_bars(db, inst)
    return {"symbol": inst.symbol, **assess(df, market, stale_after_days=settings.stale_after_days),
            "provenance": provenance(df)}


MAX_UPLOAD_BYTES = 10 * 1024 * 1024


@router.post("/import/csv")
async def import_csv(market: MarketCode = Form(...), symbol: str = Form(..., pattern=SYMBOL_PATTERN),
                     name: str = Form("", max_length=200), sector: str = Form("", max_length=100),
                     is_index: bool = Form(False),
                     file: UploadFile = File(...), db: Session = Depends(get_db)):
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "CSV larger than 10 MB")
    try:
        series = parse_csv(content, market, symbol, source_label=f"csv:{(file.filename or 'upload')[:40]}")
    except (ProviderError, ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(422, f"Could not parse CSV: {exc}") from exc
    if series.bars.empty:
        raise HTTPException(422, "CSV contained no valid rows")
    res = upsert_series(db, series, name=name, sector=sector or None, is_index=is_index)
    df = load_bars(db, require_instrument(db, market, symbol))
    return {**res, "quality": assess(df, market, stale_after_days=settings.stale_after_days)}


# ---------- scanner & signals ----------
class ScanRequest(BaseModel):
    market: MarketCode | None = None
    watchlist_only: bool = False
    min_price: float | None = None
    max_price: float | None = None
    min_change: float | None = None
    max_change: float | None = None
    min_volume: float | None = None
    min_rsi: float | None = Field(None, ge=0, le=100)
    max_rsi: float | None = Field(None, ge=0, le=100)
    max_volatility: float | None = None
    min_rs: float | None = None
    max_pe: float | None = None
    min_market_cap: float | None = None
    trend: Literal["up", "down", "sideways"] | None = None
    macd_positive: bool | None = None
    above_sma50: bool | None = None


@router.post("/scanner")
def scanner(req: ScanRequest, db: Session = Depends(get_db)):
    f = req.model_dump(exclude={"market", "watchlist_only"})
    return scan(db, req.market, req.watchlist_only, f)


@router.get("/signals/{market}/{symbol}")
def signal(market: MarketCode, symbol: str, db: Session = Depends(get_db)):
    inst = require_instrument(db, market, symbol)
    df = load_bars(db, inst)
    return generate_signal(df, market, inst.symbol, inst.name, fundamentals_of(inst),
                           stale_after_days=settings.stale_after_days, provenance=provenance(df))


@router.get("/signals")
def signals(market: MarketCode | None = None, db: Session = Depends(get_db)):
    q = select(Instrument).where(Instrument.is_index == 0)
    if market:
        q = q.where(Instrument.market == market)
    out = []
    for inst in db.scalars(q):
        df = load_bars(db, inst)
        s = generate_signal(df, inst.market, inst.symbol, inst.name, fundamentals_of(inst),
                            stale_after_days=settings.stale_after_days, provenance=provenance(df))
        out.append({k: s.get(k) for k in ["symbol", "company_name", "market", "action", "as_of", "entry_zone",
                                          "stop_loss", "target_1", "target_2", "risk_reward", "model_confidence",
                                          "scores", "explanation", "provenance"]}
                   | {"data_quality_status": s["data_quality"]["status"]})
    return out


@router.get("/analysts/{market}/{symbol}")
def analysts(market: MarketCode, symbol: str, db: Session = Depends(get_db)):
    inst = require_instrument(db, market, symbol)
    df = load_bars(db, inst)
    bench_inst = db.scalar(select(Instrument).where(Instrument.market == market, Instrument.is_index == 1))
    bench = load_bars(db, bench_inst) if bench_inst else None
    held = db.scalars(select(Holding)).all()
    total = sum(h.quantity * h.avg_price for h in held if h.instrument.market == market)
    mine = sum(h.quantity * h.avg_price for h in held if h.instrument_id == inst.id)
    return run_team(df, market, inst.symbol, inst.name, fundamentals_of(inst), bench,
                    portfolio_weight=(mine / total) if total else 0.0, provenance=provenance(df))


# ---------- backtesting ----------
class BacktestRequest(BaseModel):
    market: MarketCode
    symbol: str = Field(pattern=SYMBOL_PATTERN)
    strategy: str
    params: dict[str, float] = {}
    start: date | None = None
    end: date | None = None
    initial_capital: float = Field(100_000, gt=0, le=1e12)
    use_market_fees: bool = True
    cost_bps: float = Field(10, ge=0, le=500)
    slippage_bps: float = Field(5, ge=0, le=500)


@router.get("/backtest/strategies")
def strategies():
    return {k: {"params": v["params"], "description": v["description"]} for k, v in STRATEGIES.items()}


@router.post("/backtest")
def backtest(req: BacktestRequest, db: Session = Depends(get_db)):
    inst = require_instrument(db, req.market, req.symbol)
    df = load_bars(db, inst)
    if req.start:
        df = df[df["date"] >= req.start]
    if req.end:
        df = df[df["date"] <= req.end]
    cfg = BacktestConfig(initial_capital=req.initial_capital, slippage_bps=req.slippage_bps,
                         fee_model=fee_model_for(req.market) if req.use_market_fees else FlatBpsFeeModel(req.cost_bps),
                         lot_size=MIN_LOT.get(req.market, 1))
    try:
        res = run_backtest(df, req.strategy, {k: (int(v) if float(v).is_integer() else v) for k, v in req.params.items()}, cfg)
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return {**res, "symbol": inst.symbol, "market": inst.market, "provenance": provenance(df)}


# ---------- paper trading ----------
class AccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    market: MarketCode
    initial_cash: float | None = Field(None, gt=0, le=1e12)


class OrderCreate(BaseModel):
    symbol: str = Field(pattern=SYMBOL_PATTERN)
    side: Literal["BUY", "SELL"]
    quantity: int = Field(gt=0, le=10_000_000)


def _account(db: Session, account_id: int) -> PaperAccount:
    acct = db.get(PaperAccount, account_id)
    if acct is None:
        raise HTTPException(404, "Paper account not found")
    return acct


@router.get("/paper/accounts")
def list_accounts(db: Session = Depends(get_db)):
    return [account_summary(db, a) for a in db.scalars(select(PaperAccount))]


@router.post("/paper/accounts", status_code=201)
def new_account(req: AccountCreate, db: Session = Depends(get_db)):
    return account_summary(db, create_account(db, req.name, req.market, req.initial_cash))


@router.get("/paper/accounts/{account_id}")
def get_account(account_id: int, db: Session = Depends(get_db)):
    return account_summary(db, _account(db, account_id))


@router.post("/paper/accounts/{account_id}/orders", status_code=201)
def new_order(account_id: int, req: OrderCreate, db: Session = Depends(get_db)):
    acct = _account(db, account_id)
    inst = require_instrument(db, acct.market, req.symbol)
    try:
        o = place_order(db, acct, inst, req.side, req.quantity)
    except OrderRejected as exc:
        db.rollback()
        raise HTTPException(422, f"Order rejected: {exc}") from exc
    return {"id": o.id, "symbol": inst.symbol, "side": o.side, "quantity": o.quantity, "fill_price": o.fill_price,
            "fees": o.fees, "fee_breakdown": o.fee_breakdown, "realized_pnl": o.realized_pnl,
            "fill_type": o.fill_type, "price_bar_date": str(o.price_bar_date), "price_data_status": o.price_data_status}


@router.get("/paper/accounts/{account_id}/orders")
def list_orders(account_id: int, db: Session = Depends(get_db)):
    _account(db, account_id)
    rows = db.scalars(select(PaperOrder).where(PaperOrder.account_id == account_id).order_by(PaperOrder.id.desc()))
    return [{"id": o.id, "symbol": o.instrument.symbol, "side": o.side, "quantity": o.quantity,
             "fill_price": o.fill_price, "fees": o.fees, "realized_pnl": o.realized_pnl, "fill_type": o.fill_type,
             "price_bar_date": str(o.price_bar_date), "price_data_status": o.price_data_status,
             "created_at": o.created_at.isoformat()} for o in rows]


# ---------- portfolio & watchlist ----------
class HoldingCreate(BaseModel):
    market: MarketCode
    symbol: str = Field(pattern=SYMBOL_PATTERN)
    quantity: float = Field(gt=0)
    avg_price: float = Field(gt=0)
    purchase_date: date | None = None

    @field_validator("purchase_date")
    @classmethod
    def not_future(cls, v):
        if v and v > date.today():
            raise ValueError("purchase_date cannot be in the future")
        return v


@router.get("/portfolio")
def portfolio(db: Session = Depends(get_db)):
    return portfolio_summary(db)


@router.post("/portfolio/holdings", status_code=201)
def add_holding(req: HoldingCreate, db: Session = Depends(get_db)):
    inst = require_instrument(db, req.market, req.symbol)
    h = Holding(instrument_id=inst.id, quantity=req.quantity, avg_price=req.avg_price, purchase_date=req.purchase_date)
    db.add(h)
    db.commit()
    return {"id": h.id}


@router.delete("/portfolio/holdings/{holding_id}", status_code=204)
def delete_holding(holding_id: int, db: Session = Depends(get_db)):
    h = db.get(Holding, holding_id)
    if h is None:
        raise HTTPException(404, "Holding not found")
    db.delete(h)
    db.commit()


class WatchCreate(BaseModel):
    market: MarketCode
    symbol: str = Field(pattern=SYMBOL_PATTERN)
    note: str = Field("", max_length=300)


@router.get("/watchlist")
def watchlist(db: Session = Depends(get_db)):
    out = []
    for w in db.scalars(select(WatchlistItem)):
        out.append({"id": w.id, "note": w.note, "symbol": w.instrument.symbol, "market": w.instrument.market,
                    "snapshot": snapshot(db, w.instrument)})
    return out


@router.post("/watchlist", status_code=201)
def add_watch(req: WatchCreate, db: Session = Depends(get_db)):
    inst = require_instrument(db, req.market, req.symbol)
    if db.scalar(select(WatchlistItem).where(WatchlistItem.instrument_id == inst.id)):
        raise HTTPException(409, "Already on watchlist")
    w = WatchlistItem(instrument_id=inst.id, note=req.note)
    db.add(w)
    db.commit()
    return {"id": w.id}


@router.delete("/watchlist/{item_id}", status_code=204)
def remove_watch(item_id: int, db: Session = Depends(get_db)):
    w = db.get(WatchlistItem, item_id)
    if w is None:
        raise HTTPException(404, "Not found")
    db.delete(w)
    db.commit()


# ---------- assistant ----------
class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    market: MarketCode | None = None


@router.post("/assistant/ask")
def ask(req: AskRequest, db: Session = Depends(get_db)):
    return answer(db, req.question, req.market)
