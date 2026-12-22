"""All REST endpoints. Routers stay thin; logic lives in app/services."""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import fundamentals_of, require_company, require_instrument
from app.core.companies import CHECKED_ON, COMPANIES
from app.core.config import settings
from app.core.fees import MIN_LOT, FlatBpsFeeModel, fee_model_for
from app.core.markets import MARKETS, market_session
from app.core.security import require_admin, require_user
from app.database.session import get_db
from app.models import CorporateAction, ExchangeHoliday, Holding, Instrument, MLModel, PaperAccount, PaperOrder, User, WatchlistItem
from app.services.ai_assistant.assistant import answer
from app.services.ai_assistant.team import run_team
from app.services.analytics.backtesting.engine import BacktestConfig, run_backtest
from app.services.analytics.backtesting.portfolio import PortfolioConfig, run_portfolio_backtest
from app.services.analytics.backtesting.strategies import STRATEGIES
from app.services.analytics.ml.serve import predict_latest
from app.services.analytics.ml.train import train_market
from app.services.analytics.signals.engine import generate_signal
from app.services.analytics.signals.scanner import benchmark_instrument, scan, snapshot
from app.services.market_data.base import ProviderError
from app.services.market_data.bulk import import_bulk
from app.services.market_data.calendars import import_csv as import_holiday_csv
from app.services.market_data.calendars import list_holidays, load_into_memory
from app.services.market_data.csv_provider import parse_csv
from app.services.market_data.fundamentals import import_fundamentals
from app.services.market_data.quality import assess
from app.services.market_data.refresh import refresh_us
from app.services.market_data.registry import provider_status
from app.services.market_data.storage import load_bars, provenance, upsert_series
from app.services.paper_trading.engine import OrderRejected, account_summary, create_account, place_order
from app.services.portfolio import importer
from app.services.portfolio.service import portfolio_summary
from app.services.tracking.alerts import evaluate_all

router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])
MarketCode = Literal["NP", "IN", "US"]
SYMBOL_PATTERN = r"^[A-Za-z0-9\-\.&_]{1,32}$"


def _check_alerts(db: Session, user: User, instrument_ids: set[int] | None = None) -> dict:
    """New shared prices can trigger anyone's alerts, but only the caller's own counts are returned."""
    own = evaluate_all(db, instrument_ids, user_id=user.id)
    evaluate_all(db, instrument_ids)
    return own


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
def instruments(market: MarketCode | None = None, user: User = Depends(require_user), db: Session = Depends(get_db)):
    q = select(Instrument).order_by(Instrument.market, Instrument.symbol)
    if market:
        q = q.where(Instrument.market == market)
    if settings.allow_signup:  # names that other people imported are not shown
        mine = select(Holding.instrument_id).where(Holding.user_id == user.id)
        q = q.where(or_(Instrument.bars.any(), Instrument.id.in_(mine)))
    return [{"id": i.id, "market": i.market, "symbol": i.symbol, "name": i.name, "sector": i.sector,
             "exchange": i.exchange, "currency": i.currency, "is_index": bool(i.is_index)} for i in db.scalars(q)]


@router.get("/companies")
def companies(user: User = Depends(require_user), db: Session = Depends(get_db)):
    """Every company listed on NEPSE, whether or not the app has its prices."""
    priced = set(db.scalars(select(Instrument.symbol).where(Instrument.market == "NP", Instrument.bars.any())))
    watched = set(db.scalars(select(Instrument.symbol).join(WatchlistItem, WatchlistItem.instrument_id == Instrument.id)
                             .where(Instrument.market == "NP", WatchlistItem.user_id == user.id)))
    return {"checked_on": CHECKED_ON, "companies": [
        {**c, "has_prices": s in priced, "watched": s in watched} for s, c in COMPANIES.items()]}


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


@router.post("/import/csv", dependencies=[Depends(require_admin)])
async def import_csv(market: MarketCode = Form(...), symbol: str = Form(..., pattern=SYMBOL_PATTERN),
                     name: str = Form("", max_length=200), sector: str = Form("", max_length=100),
                     is_index: bool = Form(False),
                     file: UploadFile = File(...), user: User = Depends(require_user), db: Session = Depends(get_db)):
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
    inst = require_instrument(db, market, symbol)
    df = load_bars(db, inst)
    return {**res, "quality": assess(df, market, stale_after_days=settings.stale_after_days),
            "alerts": _check_alerts(db, user, {inst.id})}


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
    min_rs_index: float | None = None
    min_market_cap: float | None = None
    trend: Literal["up", "down", "sideways"] | None = None
    macd_positive: bool | None = None
    above_sma50: bool | None = None


@router.post("/scanner")
def scanner(req: ScanRequest, user: User = Depends(require_user), db: Session = Depends(get_db)):
    f = req.model_dump(exclude={"market", "watchlist_only"})
    return scan(db, req.market, req.watchlist_only, f, user_id=user.id)


@router.get("/signals/{market}/{symbol}")
def signal(market: MarketCode, symbol: str, db: Session = Depends(get_db)):
    inst = require_instrument(db, market, symbol)
    df = load_bars(db, inst)
    return generate_signal(df, market, inst.symbol, inst.name, fundamentals_of(inst),
                           stale_after_days=settings.stale_after_days, provenance=provenance(df),
                           ml=predict_latest(db, market, df))


@router.get("/signals")
def signals(market: MarketCode | None = None, db: Session = Depends(get_db)):
    q = select(Instrument).where(Instrument.is_index == 0)
    if market:
        q = q.where(Instrument.market == market)
    out = []
    for inst in db.scalars(q):
        df = load_bars(db, inst)
        s = generate_signal(df, inst.market, inst.symbol, inst.name, fundamentals_of(inst),
                            stale_after_days=settings.stale_after_days, provenance=provenance(df),
                            ml=predict_latest(db, inst.market, df))
        out.append({k: s.get(k) for k in ["symbol", "company_name", "market", "action", "as_of", "entry_zone",
                                          "stop_loss", "target_1", "target_2", "risk_reward", "model_confidence", "confidence_source",
                                          "scores", "explanation", "provenance"]}
                   | {"data_quality_status": s["data_quality"]["status"]})
    return out


@router.get("/analysts/{market}/{symbol}")
def analysts(market: MarketCode, symbol: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    inst = require_instrument(db, market, symbol)
    df = load_bars(db, inst)
    bench_inst = benchmark_instrument(db, market)
    bench = load_bars(db, bench_inst) if bench_inst else None
    held = db.scalars(select(Holding).where(Holding.user_id == user.id)).all()
    total = sum(h.quantity * h.avg_price for h in held if h.instrument.market == market)
    mine = sum(h.quantity * h.avg_price for h in held if h.instrument_id == inst.id)
    return run_team(df, market, inst.symbol, inst.name, fundamentals_of(inst), bench,
                    portfolio_weight=(mine / total) if total else 0.0, provenance=provenance(df),
                    ml=predict_latest(db, market, df))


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
    if req.start and req.end and req.start > req.end:
        raise HTTPException(422, "Backtest start date must be on or before end date")
    inst = require_instrument(db, req.market, req.symbol)
    source_df = load_bars(db, inst)
    quality = assess(source_df, req.market, stale_after_days=settings.stale_after_days)
    if quality["status"] == "fail":
        reasons = "; ".join(quality["issues"])
        raise HTTPException(422, f"Backtest blocked by market-data quality checks: {reasons}")
    if quality["stale"]:
        raise HTTPException(422, f"Backtest blocked: latest market data is stale ({quality['last_date']})")
    df = source_df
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


def _account(db: Session, account_id: int, user_id: int) -> PaperAccount:
    acct = db.scalar(select(PaperAccount).where(PaperAccount.id == account_id, PaperAccount.user_id == user_id))
    if acct is None:
        raise HTTPException(404, "Paper account not found")
    return acct


@router.get("/paper/accounts")
def list_accounts(user: User = Depends(require_user), db: Session = Depends(get_db)):
    return [account_summary(db, a) for a in db.scalars(select(PaperAccount).where(PaperAccount.user_id == user.id))]


@router.post("/paper/accounts", status_code=201)
def new_account(req: AccountCreate, user: User = Depends(require_user), db: Session = Depends(get_db)):
    return account_summary(db, create_account(db, user.id, req.name, req.market, req.initial_cash))


@router.get("/paper/accounts/{account_id}")
def get_account(account_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)):
    return account_summary(db, _account(db, account_id, user.id))


@router.post("/paper/accounts/{account_id}/orders", status_code=201)
def new_order(account_id: int, req: OrderCreate, user: User = Depends(require_user), db: Session = Depends(get_db)):
    acct = _account(db, account_id, user.id)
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
def list_orders(account_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)):
    _account(db, account_id, user.id)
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
def portfolio(user: User = Depends(require_user), db: Session = Depends(get_db)):
    return portfolio_summary(db, user.id)


@router.post("/portfolio/holdings", status_code=201)
def add_holding(req: HoldingCreate, user: User = Depends(require_user), db: Session = Depends(get_db)):
    inst = require_company(db, req.market, req.symbol)
    h = Holding(user_id=user.id, instrument_id=inst.id, quantity=req.quantity, avg_price=req.avg_price, purchase_date=req.purchase_date)
    db.add(h)
    db.commit()
    return {"id": h.id}


class ImportPreview(BaseModel):
    tables: list[Annotated[str, Field(max_length=1_000_000)]] = Field(min_length=1, max_length=5)


class ImportRow(BaseModel):
    symbol: str = Field(pattern=SYMBOL_PATTERN)
    quantity: float = Field(gt=0, le=importer.MAX_NUMBER)
    avg_price: float = Field(gt=0, le=importer.MAX_NUMBER)


class ImportSave(BaseModel):
    rows: list[ImportRow] = Field(min_length=1, max_length=importer.MAX_ROWS)

    @field_validator("rows")
    @classmethod
    def one_row_per_share(cls, v):
        if len({r.symbol.upper() for r in v}) != len(v):
            raise ValueError("the same share is listed twice")
        return v


@router.post("/portfolio/import/preview")
def preview_import(req: ImportPreview, user: User = Depends(require_user), db: Session = Depends(get_db)):
    try:
        return importer.preview(db, user.id, req.tables)
    except importer.ImportProblem as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/portfolio/import")
def save_import(req: ImportSave, user: User = Depends(require_user), db: Session = Depends(get_db)):
    try:
        return importer.save(db, user.id, [r.model_dump() for r in req.rows])
    except importer.ImportProblem as exc:
        raise HTTPException(422, str(exc)) from exc


@router.delete("/portfolio/holdings/{holding_id}", status_code=204)
def delete_holding(holding_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)):
    h = db.scalar(select(Holding).where(Holding.id == holding_id, Holding.user_id == user.id))
    if h is None:
        raise HTTPException(404, "Holding not found")
    db.delete(h)
    db.commit()


class WatchCreate(BaseModel):
    market: MarketCode
    symbol: str = Field(pattern=SYMBOL_PATTERN)
    note: str = Field("", max_length=300)


@router.get("/watchlist")
def watchlist(user: User = Depends(require_user), db: Session = Depends(get_db)):
    out = []
    for w in db.scalars(select(WatchlistItem).where(WatchlistItem.user_id == user.id)):
        out.append({"id": w.id, "note": w.note, "symbol": w.instrument.symbol, "market": w.instrument.market,
                    "snapshot": snapshot(db, w.instrument)})
    return out


@router.post("/watchlist", status_code=201)
def add_watch(req: WatchCreate, user: User = Depends(require_user), db: Session = Depends(get_db)):
    inst = require_company(db, req.market, req.symbol)
    if db.scalar(select(WatchlistItem).where(WatchlistItem.user_id == user.id, WatchlistItem.instrument_id == inst.id)):
        raise HTTPException(409, "Already on watchlist")
    w = WatchlistItem(user_id=user.id, instrument_id=inst.id, note=req.note)
    db.add(w)
    db.commit()
    return {"id": w.id}


@router.delete("/watchlist/{item_id}", status_code=204)
def remove_watch(item_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)):
    w = db.scalar(select(WatchlistItem).where(WatchlistItem.id == item_id, WatchlistItem.user_id == user.id))
    if w is None:
        raise HTTPException(404, "Not found")
    db.delete(w)
    db.commit()


# ---------- assistant ----------
class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    market: MarketCode | None = None


@router.post("/assistant/ask")
def ask(req: AskRequest, user: User = Depends(require_user), db: Session = Depends(get_db)):
    return answer(db, req.question, user.id, req.market)


# ---------- holiday calendars ----------
@router.get("/holidays/{market}")
def holidays(market: MarketCode, db: Session = Depends(get_db)):
    return list_holidays(db, market)


@router.post("/holidays/{market}/import", dependencies=[Depends(require_admin)])
async def import_holidays(market: MarketCode, file: UploadFile = File(...), db: Session = Depends(get_db)):
    try:
        return import_holiday_csv(db, market, await _read_upload(file))
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(422, f"Could not import holidays: {exc}") from exc


@router.delete("/holidays/{market}/{holiday_id}", dependencies=[Depends(require_admin)], status_code=204)
def delete_holiday(market: MarketCode, holiday_id: int, db: Session = Depends(get_db)):
    h = db.get(ExchangeHoliday, holiday_id)
    if h is None or h.market != market:
        raise HTTPException(404, "Holiday not found")
    db.delete(h)
    db.commit()
    load_into_memory(db)


# ---------- corporate actions ----------
class CorporateActionCreate(BaseModel):
    market: MarketCode
    symbol: str = Field(pattern=SYMBOL_PATTERN)
    ex_date: date
    action_type: Literal["split", "bonus"]
    # split: new shares per old share (2-for-1 -> 2). bonus: percent (10% bonus -> 10).
    value: float = Field(gt=0, le=10_000)
    note: str = Field("", max_length=300)


@router.get("/corporate-actions/{market}/{symbol}")
def corporate_actions(market: MarketCode, symbol: str, db: Session = Depends(get_db)):
    inst = require_instrument(db, market, symbol)
    rows = db.scalars(select(CorporateAction).where(CorporateAction.instrument_id == inst.id).order_by(CorporateAction.ex_date))
    return [{"id": a.id, "ex_date": str(a.ex_date), "action_type": a.action_type, "factor": a.factor, "note": a.note} for a in rows]


@router.post("/corporate-actions", dependencies=[Depends(require_admin)], status_code=201)
def add_corporate_action(req: CorporateActionCreate, db: Session = Depends(get_db)):
    inst = require_instrument(db, req.market, req.symbol)
    factor = req.value if req.action_type == "split" else 1 + req.value / 100
    if db.scalar(select(CorporateAction).where(CorporateAction.instrument_id == inst.id, CorporateAction.ex_date == req.ex_date,
                                               CorporateAction.action_type == req.action_type)):
        raise HTTPException(409, "This action is already recorded")
    a = CorporateAction(instrument_id=inst.id, ex_date=req.ex_date, action_type=req.action_type, factor=factor, note=req.note)
    db.add(a)
    db.commit()
    return {"id": a.id, "factor": factor}


@router.delete("/corporate-actions/{action_id}", dependencies=[Depends(require_admin)], status_code=204)
def delete_corporate_action(action_id: int, db: Session = Depends(get_db)):
    a = db.get(CorporateAction, action_id)
    if a is None:
        raise HTTPException(404, "Not found")
    db.delete(a)
    db.commit()


# ---------- bulk & fundamentals import ----------
async def _read_upload(file: UploadFile) -> bytes:
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File larger than 10 MB")
    return content


@router.post("/import/bulk", dependencies=[Depends(require_admin)])
async def import_bulk_csv(market: MarketCode = Form(...),
                          layout: Literal["auto", "generic", "nse_legacy", "nse_udiff", "nepse_price"] = Form("auto"),
                          file: UploadFile = File(...), user: User = Depends(require_user), db: Session = Depends(get_db)):
    content = await _read_upload(file)
    try:
        res = import_bulk(db, market, content, layout, source_label=f"bulk:{(file.filename or 'upload')[:40]}")
    except (ProviderError, ValueError, KeyError, UnicodeDecodeError) as exc:
        db.rollback()
        raise HTTPException(422, f"Could not import: {exc}") from exc
    return {**res, "alerts": _check_alerts(db, user)}


@router.post("/import/fundamentals", dependencies=[Depends(require_admin)])
async def import_fundamentals_csv(market: MarketCode = Form(...), source: str = Form(..., min_length=1, max_length=100),
                                  file: UploadFile = File(...), db: Session = Depends(get_db)):
    try:
        return import_fundamentals(db, market, await _read_upload(file), source)
    except (ValueError, UnicodeDecodeError) as exc:
        db.rollback()
        raise HTTPException(422, f"Could not import fundamentals: {exc}") from exc


# ---------- provider refresh ----------
class RefreshRequest(BaseModel):
    symbols: list[str] = Field(min_length=1, max_length=25)

    @field_validator("symbols")
    @classmethod
    def valid_symbols(cls, v):
        import re
        bad = [s for s in v if not re.fullmatch(SYMBOL_PATTERN, s)]
        if bad:
            raise ValueError(f"invalid symbols: {bad}")
        return [s.upper() for s in v]


@router.post("/providers/alpha-vantage/refresh", dependencies=[Depends(require_admin)])
def refresh_alpha_vantage(req: RefreshRequest, user: User = Depends(require_user), db: Session = Depends(get_db)):
    try:
        res = refresh_us(db, req.symbols)
    except ProviderError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {**res, "alerts": _check_alerts(db, user)}


class PortfolioBacktestRequest(BaseModel):
    market: MarketCode
    symbols: list[str] = Field(default_factory=list, max_length=50)  # empty = all stocks in the market (max 50)
    strategy: str
    params: dict[str, float] = {}
    start: date | None = None
    end: date | None = None
    initial_capital: float = Field(1_000_000, gt=0, le=1e12)
    sizing: Literal["equal", "risk"] = "equal"
    max_positions: int = Field(10, ge=1, le=50)
    risk_fraction: float = Field(0.01, gt=0, le=0.1)
    max_position_fraction: float = Field(0.2, gt=0, le=1)
    use_market_fees: bool = True
    cost_bps: float = Field(10, ge=0, le=500)
    slippage_bps: float = Field(5, ge=0, le=500)


@router.post("/backtest/portfolio")
def backtest_portfolio(req: PortfolioBacktestRequest, db: Session = Depends(get_db)):
    if req.start and req.end and req.start > req.end:
        raise HTTPException(422, "Backtest start date must be on or before end date")
    q = select(Instrument).where(Instrument.market == req.market, Instrument.is_index == 0)
    wanted = {s.upper() for s in req.symbols}
    frames = {}
    quality_failures = []
    for inst in db.scalars(q):
        if wanted and inst.symbol not in wanted:
            continue
        source_df = load_bars(db, inst)
        if source_df.empty:
            quality_failures.append(f"{inst.symbol}: no price history")
            continue
        quality = assess(source_df, req.market, stale_after_days=settings.stale_after_days)
        if quality["status"] == "fail":
            quality_failures.append(f"{inst.symbol}: {'; '.join(quality['issues'])}")
            continue
        if quality["stale"]:
            quality_failures.append(f"{inst.symbol}: stale data ({quality['last_date']})")
            continue
        df = source_df
        if req.start:
            df = df[df["date"] >= req.start]
        if req.end:
            df = df[df["date"] <= req.end]
        frames[inst.symbol] = df
        if len(frames) >= 50:
            break
    # Stocks the user picked must all be usable; for "all stocks" the unusable ones are left out and reported.
    if quality_failures and (wanted or not frames):
        raise HTTPException(422, "Portfolio backtest blocked by market-data quality checks: " + " | ".join(quality_failures[:10]))
    missing = sorted(wanted - set(frames))
    if missing:
        raise HTTPException(404, f"Not found in {req.market}: {', '.join(missing)}")
    cfg = PortfolioConfig(initial_capital=req.initial_capital, slippage_bps=req.slippage_bps,
                          fee_model=fee_model_for(req.market) if req.use_market_fees else FlatBpsFeeModel(req.cost_bps),
                          lot_size=MIN_LOT.get(req.market, 1), sizing=req.sizing, max_positions=req.max_positions,
                          risk_fraction=req.risk_fraction, max_position_fraction=req.max_position_fraction)
    try:
        result = run_portfolio_backtest(frames, req.strategy,
                                        {k: (int(v) if float(v).is_integer() else v) for k, v in req.params.items()}, cfg)
        return {**result, "skipped": quality_failures}
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc


# ---------- machine learning ----------
class TrainRequest(BaseModel):
    market: MarketCode
    horizon: int = Field(5, ge=1, le=60)
    model_type: Literal["auto", "logistic", "gradient_boosting", "xgboost"] = "auto"
    symbols: list[str] = Field(default_factory=list, max_length=500)


def _model_summary(m: MLModel) -> dict:
    c = m.report["candidates"][m.model_type]["oos"]
    return {"id": m.id, "market": m.market, "horizon": m.horizon, "model_type": m.model_type, "status": m.status,
            "created_at": m.created_at.isoformat(), "oos_auc": c["auc"], "oos_brier": c["brier"], "oos_n": c["n"],
            "rule_auc": m.report["baselines"]["rule_engine"]["auc"], "gate_reasons": m.report["gate"]["reasons"],
            "data_statuses": m.report.get("data_statuses"), "symbols": len(m.report.get("symbols", []))}


@router.post("/ml/train", dependencies=[Depends(require_admin)], status_code=201)
def ml_train(req: TrainRequest, db: Session = Depends(get_db)):
    try:
        rec = train_market(db, req.market, req.horizon, req.model_type, [s.upper() for s in req.symbols] or None)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    return {**_model_summary(rec), "report": rec.report}


@router.get("/ml/models")
def ml_models(market: MarketCode | None = None, db: Session = Depends(get_db)):
    q = select(MLModel).order_by(MLModel.id.desc())
    if market:
        q = q.where(MLModel.market == market)
    return [_model_summary(m) for m in db.scalars(q)]


@router.get("/ml/models/{model_id}")
def ml_model(model_id: int, db: Session = Depends(get_db)):
    m = db.get(MLModel, model_id)
    if m is None:
        raise HTTPException(404, "Model not found")
    return {**_model_summary(m), "report": m.report}


@router.post("/ml/models/{model_id}/retire", dependencies=[Depends(require_admin)])
def ml_retire(model_id: int, db: Session = Depends(get_db)):
    m = db.get(MLModel, model_id)
    if m is None:
        raise HTTPException(404, "Model not found")
    m.status = "retired"
    db.commit()
    return _model_summary(m)
