"""Public endpoints: health checks and login. Everything else requires a session."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import REAL_TRADING_ENABLED, settings
from app.core.security import (
    COOKIE_NAME,
    authenticate,
    check_csrf,
    current_user,
    end_session,
    start_session,
)
from app.database.session import get_db
from app.models import User
from app.services.market_data.registry import provider_status

public = APIRouter(prefix="/api")


@public.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name, "real_trading_enabled": REAL_TRADING_ENABLED}


@public.get("/health/ready")
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - exercised only when DB is down
        raise HTTPException(503, f"database unavailable: {type(exc).__name__}") from exc
    return {"status": "ready", "database": "ok", "providers": provider_status()}


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


@public.get("/auth/status")
def auth_status(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    return {"authenticated": user is not None, "username": user.username if user else None,
            "user_exists": (db.scalar(select(func.count(User.id))) or 0) > 0}


@public.post("/auth/login")
def login(req: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    check_csrf(request)
    user = authenticate(db, req.username, req.password)
    token, expires = start_session(db, user)
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="strict", secure=settings.cookie_secure,
                        max_age=settings.session_hours * 3600, path="/")
    return {"username": user.username, "expires_at": expires.isoformat()}


@public.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    check_csrf(request)
    end_session(db, request.cookies.get(COOKIE_NAME))
    response.delete_cookie(COOKIE_NAME, path="/")
