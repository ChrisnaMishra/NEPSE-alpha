"""Virtual trading against recorded prices. Every fill is a SIMULATED_FILL at the latest
stored close, and the order records which bar, source and data status were used."""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import REAL_TRADING_ENABLED, settings
from app.core.fees import MIN_LOT, fee_model_for
from app.core.markets import get_market
from app.models import Instrument, PaperAccount, PaperOrder, PaperPosition, PriceBar


class OrderRejected(ValueError):
    pass


def create_account(db: Session, user_id: int, name: str, market: str, initial_cash: float | None = None) -> PaperAccount:
    m = get_market(market)
    cash = float(initial_cash if initial_cash is not None else settings.paper_initial_capital)
    if cash <= 0:
        raise ValueError("initial cash must be positive")
    acct = PaperAccount(user_id=user_id, name=name, market=m.code, currency=m.currency, initial_cash=cash, cash=cash)
    db.add(acct)
    db.commit()
    return acct


def latest_bar(db: Session, instrument_id: int) -> PriceBar | None:
    return db.scalar(select(PriceBar).where(PriceBar.instrument_id == instrument_id)
                     .order_by(PriceBar.date.desc()).limit(1))


def place_order(db: Session, account: PaperAccount, instrument: Instrument, side: str,
                quantity: float, today: date | None = None) -> PaperOrder:
    assert REAL_TRADING_ENABLED is False  # paper only, by construction
    side = side.upper()
    if side not in ("BUY", "SELL"):
        raise OrderRejected("side must be BUY or SELL")
    if instrument.market != account.market:
        raise OrderRejected(f"Account trades {account.market}; instrument is {instrument.market}")
    if instrument.is_index:
        raise OrderRejected("Indices cannot be traded")
    lot = MIN_LOT.get(account.market, 1)
    if quantity <= 0 or quantity != int(quantity) or int(quantity) % lot:
        raise OrderRejected(f"Quantity must be a positive whole multiple of {lot}")
    bar = latest_bar(db, instrument.id)
    if bar is None:
        raise OrderRejected("No recorded price for this instrument; order refused")
    current_date = today or date.today()
    if bar.date > current_date:
        raise OrderRejected(f"Latest recorded price is future-dated ({bar.date}); order refused")
    age = (current_date - bar.date).days
    if age > settings.stale_after_days:
        raise OrderRejected(f"Latest price is {age} days old (limit {settings.stale_after_days}); order refused")

    price = bar.close
    fb = fee_model_for(account.market).calculate(side, quantity, price)
    pos = db.scalar(select(PaperPosition).where(PaperPosition.account_id == account.id,
                                                PaperPosition.instrument_id == instrument.id))
    realized = 0.0
    if side == "BUY":
        cost = quantity * price + fb.total
        if cost > account.cash + 1e-9:
            raise OrderRejected(f"Insufficient cash: need {cost:.2f}, have {account.cash:.2f}")
        account.cash -= cost
        if pos is None:
            pos = PaperPosition(account_id=account.id, instrument_id=instrument.id, quantity=0, avg_cost=0)
            db.add(pos)
        pos.avg_cost = (pos.avg_cost * pos.quantity + cost) / (pos.quantity + quantity)
        pos.quantity += quantity
    else:
        if pos is None or pos.quantity < quantity:
            raise OrderRejected("Cannot sell more than held (no short selling)")
        proceeds = quantity * price - fb.total
        realized = proceeds - pos.avg_cost * quantity
        account.cash += proceeds
        account.realized_pnl += realized
        pos.quantity -= quantity
        if pos.quantity == 0:
            db.delete(pos)
    account.fees_paid += fb.total
    order = PaperOrder(account_id=account.id, instrument_id=instrument.id, side=side, quantity=quantity,
                       fill_price=price, price_bar_date=bar.date, price_source=bar.source,
                       price_data_status=bar.data_status, fees=fb.total, fee_breakdown=fb.as_dict(),
                       realized_pnl=round(realized, 4), fill_type="SIMULATED_FILL")
    db.add(order)
    db.commit()
    return order


def account_summary(db: Session, account: PaperAccount) -> dict:
    positions, mv, unreal = [], 0.0, 0.0
    for p in account.positions:
        bar = latest_bar(db, p.instrument_id)
        px = bar.close if bar else None
        value = p.quantity * px if px is not None else None
        u = value - p.quantity * p.avg_cost if value is not None else None
        mv += value or 0
        unreal += u or 0
        positions.append({"symbol": p.instrument.symbol, "quantity": p.quantity,
                          "avg_cost": round(p.avg_cost, 4), "last_price": px,
                          "price_date": str(bar.date) if bar else None,
                          "data_status": bar.data_status if bar else None,
                          "market_value": None if value is None else round(value, 2),
                          "unrealized_pnl": None if u is None else round(u, 2)})
    equity = account.cash + mv
    return {"id": account.id, "name": account.name, "market": account.market, "currency": account.currency,
            "initial_cash": account.initial_cash, "cash": round(account.cash, 2),
            "market_value": round(mv, 2), "equity": round(equity, 2),
            "realized_pnl": round(account.realized_pnl, 2), "unrealized_pnl": round(unreal, 2),
            "total_return": round(equity / account.initial_cash - 1, 6), "fees_paid": round(account.fees_paid, 2),
            "positions": positions, "mode": "PAPER (simulated fills)"}
