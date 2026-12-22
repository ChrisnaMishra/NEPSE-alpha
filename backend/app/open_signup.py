"""Open sign-up mode (ALLOW_SIGNUP=true): anyone may create a private account.

People who are not the owner must never see real market prices or signals made from them, because
showing those publicly needs permission from the data owner and possibly from the regulator. So
in this mode the whole server holds simulated prices only: it won't start on a database with
real prices, and every way of importing prices is refused, for the owner too.
"""
from __future__ import annotations

import logging
import threading
from datetime import date

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.core.ratelimit import RateLimiter
from app.database.session import SessionLocal
from app.models import PriceBar
from app.services.market_data.demo_data import load_demo_prices

log = logging.getLogger(__name__)

PRICE_IMPORTS = ("/api/import/", "/api/providers/")
CALCULATIONS = ("/api/scanner", "/api/backtest", "/api/assistant/")
PASSWORD_PATHS = {"/api/auth/login", "/api/auth/recover", "/api/auth/password", "/api/auth/recovery-code",
                  "/api/auth/delete-account"}
MAX_BODY_BYTES = 6 * 1024 * 1024
PER_MINUTE = {"api": (240, 3000), "calculation": (30, 120), "password": (10, 120)}
PER_HOUR = {"signup": (5, 200)}
REFRESH_CHECK_SECONDS = 900


def _refuse(status: int, detail: str, **headers: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status, headers=headers)


def install(app: FastAPI) -> None:
    minute, hour = RateLimiter(PER_MINUTE), RateLimiter(PER_HOUR, window_seconds=3600)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        if not path.startswith("/api") or path == "/api/health":  # the host's health check is never limited
            return await call_next(request)
        visitor = request.client.host if request.client else "unknown"
        write = request.method == "POST"
        kind = ("password" if write and path in PASSWORD_PATHS
                else "calculation" if write and path.startswith(CALCULATIONS) else "api")
        if not minute.allow(visitor, kind):
            return _refuse(429, "Too many requests. Please try again in a minute.", **{"Retry-After": "60"})
        if write and path == "/api/auth/signup" and not hour.allow(visitor, "signup"):
            return _refuse(429, "Too many new accounts from here. Please try again in an hour.", **{"Retry-After": "3600"})
        if write and path.startswith(PRICE_IMPORTS):
            return _refuse(403, "This server is open to the public, so it only uses made-up practice prices.")
        length = request.headers.get("content-length", "0")
        if "transfer-encoding" in request.headers or not length.isdigit() or int(length) > MAX_BODY_BYTES:
            return _refuse(413, "This request is too large.")
        return await call_next(request)


def _load_prices() -> None:
    with SessionLocal() as db:
        if db.scalar(select(PriceBar.id).where(PriceBar.data_status != "simulated").limit(1)) is not None:
            raise RuntimeError("ALLOW_SIGNUP is on, but this database has real prices, which can't be shown to the "
                               "public. Use a separate database (DATABASE_URL), or turn ALLOW_SIGNUP off.")
        load_demo_prices(db)


def _refresh_daily(stop: threading.Event) -> None:
    loaded_on = date.today()
    while not stop.wait(REFRESH_CHECK_SECONDS):
        if date.today() != loaded_on:
            try:
                _load_prices()
                loaded_on = date.today()
            except Exception:
                log.exception("Practice prices were not refreshed; trying again later")


def start() -> threading.Event:
    _load_prices()
    stop = threading.Event()
    threading.Thread(target=_refresh_daily, args=(stop,), name="practice-prices", daemon=True).start()
    return stop
