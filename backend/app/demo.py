"""Public, view-only demo mode (DEMO_MODE=true).

Every visitor shares one built-in user and simulated data in a throwaway database (see
`config._database_url`), so a demo server never opens a real one. Anything that would change
data is refused here, before it reaches a route: only the calculations listed in
READ_ONLY_POSTS are allowed. New write routes are therefore blocked by default.
"""
from __future__ import annotations

import logging
import secrets
import threading
import time
from collections import Counter
from datetime import date

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import DEMO_USERNAME, create_user
from app.database.session import SessionLocal
from app.models import AlertRule, Holding, Instrument, User
from app.services.market_data.demo_data import add_demo_watchlist, load_demo_prices
from app.services.market_data.storage import load_bars
from app.services.paper_trading.engine import create_account, place_order
from app.services.tracking.alerts import evaluate_all
from app.services.tracking.history import record_current

log = logging.getLogger(__name__)

READ_ONLY_POSTS = frozenset({"/api/scanner", "/api/backtest", "/api/backtest/portfolio", "/api/assistant/ask"})
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
MAX_BODY_BYTES = 16 * 1024
WINDOW_SECONDS = 60
# Requests per minute. The totals also protect the server when many addresses are used at once.
LIMITS = {"api": (240, 1200), "calculation": (40, 120)}  # kind: (per visitor, everyone together)
REFRESH_CHECK_SECONDS = 900


class RateLimiter:
    """Fixed one-minute windows, in memory (the demo runs as a single process)."""

    def __init__(self, limits: dict[str, tuple[int, int]] | None = None, clock=time.monotonic):
        self.limits, self.clock = limits or LIMITS, clock
        self.window, self.counts = -1, Counter()

    def allow(self, visitor: str, kind: str) -> bool:
        window = int(self.clock() // WINDOW_SECONDS)
        if window != self.window:
            self.window, self.counts = window, Counter()
        per_visitor, total = self.limits[kind]
        if self.counts[kind, visitor] >= per_visitor or self.counts[kind, None] >= total:
            return False
        self.counts[kind, visitor] += 1
        self.counts[kind, None] += 1
        return True


def _refuse(status: int, detail: str, **headers: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status, headers=headers)


def install(app: FastAPI, limiter: RateLimiter | None = None) -> None:
    limiter = limiter or RateLimiter()

    @app.middleware("http")
    async def view_only(request: Request, call_next):
        path = request.url.path
        if not path.startswith("/api"):
            if request.method not in SAFE_METHODS:
                return _refuse(405, "Method not allowed")
            return await call_next(request)
        calculation = request.method == "POST" and path in READ_ONLY_POSTS
        if request.method not in SAFE_METHODS and not calculation:
            return _refuse(403, "This is a view-only demo, so nothing can be changed here.")
        if calculation:
            length = request.headers.get("content-length", "")
            if not length.isdigit() or int(length) > MAX_BODY_BYTES:
                return _refuse(413, "Request is too large for the demo.")
        # The host's health check must never be rate limited.
        if path != "/api/health":
            visitor = request.client.host if request.client else "unknown"
            if not limiter.allow(visitor, "calculation" if calculation else "api"):
                return _refuse(429, "The demo is busy. Please try again in a minute.", **{"Retry-After": "60"})
        return await call_next(request)


def seed(db: Session) -> None:
    """Load the simulated stocks and, the first time, example personal data so no page is empty."""
    loaded = load_demo_prices(db)
    if db.scalar(select(User).where(User.username == DEMO_USERNAME)) is not None:
        return
    # Nobody knows this password, and signing in is refused in demo mode anyway.
    user = create_user(db, DEMO_USERNAME, secrets.token_urlsafe(32), role="demo")
    add_demo_watchlist(db, user.id, loaded)
    stocks = {i.symbol: i for i in db.scalars(select(Instrument))}
    accounts = {m: create_account(db, user.id, f"{m} demo account", m) for m in ("NP", "IN", "US")}
    for market, symbol, quantity in (("NP", "DEMO-NPBANK", 100), ("NP", "DEMO-NPINS", 50),
                                     ("IN", "DEMO-INIT", 10), ("US", "DEMO-USTECH", 15)):
        cost = float(load_bars(db, stocks[symbol])["close"].iloc[-30])  # as if bought 30 sessions ago
        db.add(Holding(user_id=user.id, instrument_id=stocks[symbol].id, quantity=quantity, avg_price=cost))
        place_order(db, accounts[market], stocks[symbol], "BUY", quantity)
    for symbol, kind, threshold in (("DEMO-NPBANK", "price_above", 1.0), ("DEMO-NPHYDRO", "rsi_below", 30.0),
                                    ("DEMO-USTECH", "signal_buy", None)):
        db.add(AlertRule(user_id=user.id, instrument_id=stocks[symbol].id, kind=kind, threshold=threshold, note="demo"))
    db.commit()
    evaluate_all(db, user_id=user.id)
    record_current(db)


def _refresh_daily(stop: threading.Event) -> None:
    """Keep prices recent on a server that stays up for days, so signals are not withheld as stale."""
    loaded_on = date.today()
    while not stop.wait(REFRESH_CHECK_SECONDS):
        if date.today() == loaded_on:
            continue
        try:
            with SessionLocal() as db:
                seed(db)
            loaded_on = date.today()
        except Exception:
            log.exception("Demo prices were not refreshed; trying again later")


def start() -> threading.Event:
    """Seed the demo and start the daily refresh. Set the returned event to stop it."""
    with SessionLocal() as db:
        seed(db)
    stop = threading.Event()
    threading.Thread(target=_refresh_daily, args=(stop,), name="demo-refresh", daemon=True).start()
    return stop
