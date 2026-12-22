"""Public endpoints: health checks and login. Everything else requires a session."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.config import REAL_TRADING_ENABLED, settings
from app.core.security import (
    COOKIE_NAME,
    authenticate,
    check_csrf,
    create_user,
    current_user,
    end_session,
    hash_password,
    start_session,
    verify_password,
)
from app.database.session import get_db
from app.models import AuthSession, User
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


LOCAL_NAMES = {"127.0.0.1", "localhost", "::1"}


def _can_create_first_user(request: Request, db: Session) -> bool:
    """The first login may be created in the browser only on the computer running the app.

    Otherwise a stranger could claim a new server before its owner. The Host check stops other
    websites from reaching it through DNS rebinding; forwarding headers mean a proxy is in between.
    """
    local = (request.client is not None and request.client.host in LOCAL_NAMES
             and request.url.hostname in LOCAL_NAMES
             and not any(h in request.headers for h in ("x-forwarded-for", "forwarded", "x-real-ip")))
    return local and not settings.demo_mode and db.scalar(select(User.id).limit(1)) is None


@public.get("/auth/status")
def auth_status(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    return {"authenticated": user is not None, "username": user.username if user else None,
            "role": user.role if user else None,
            "must_change_password": bool(user and user.must_change_password),
            "user_exists": (db.scalar(select(func.count(User.id))) or 0) > 0,
            "can_create_user": _can_create_first_user(request, db), "demo": settings.demo_mode}


@public.post("/auth/login")
def login(req: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    check_csrf(request)
    user = authenticate(db, req.username, req.password)
    token, expires = start_session(db, user)
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="strict", secure=settings.cookie_secure,
                        max_age=settings.session_hours * 3600, path="/")
    return {"username": user.username, "expires_at": expires.isoformat()}


class FirstUserRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=10, max_length=256)


@public.post("/auth/setup", status_code=201)
def create_first_user(req: FirstUserRequest, request: Request, db: Session = Depends(get_db)):
    check_csrf(request)
    if not _can_create_first_user(request, db):
        raise HTTPException(403, "A login can only be created here once, on the computer running the app")
    try:
        user = create_user(db, req.username, req.password)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"username": user.username}


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=10, max_length=256)


@public.post("/auth/password")
def change_password(req: PasswordChangeRequest, request: Request, response: Response,
                    db: Session = Depends(get_db)):
    check_csrf(request)
    user = current_user(request, db)
    if user is None:
        raise HTTPException(401, "Not authenticated")
    if not verify_password(req.current_password, user.password_hash):
        raise HTTPException(403, "Current password is incorrect")
    try:
        user.password_hash = hash_password(req.new_password)
        user.must_change_password = 0
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    # Revoke every existing session, then issue one fresh session to this device.
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    db.commit()
    token, expires = start_session(db, user)
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="strict", secure=settings.cookie_secure,
                        max_age=settings.session_hours * 3600, path="/")
    return {"status": "password_changed", "expires_at": expires.isoformat()}


@public.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    check_csrf(request)
    end_session(db, request.cookies.get(COOKIE_NAME))
    response.delete_cookie(COOKIE_NAME, path="/")
