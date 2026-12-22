"""Public endpoints: health checks and login. Everything else requires a session."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.brokers import broker_list
from app.core.config import REAL_TRADING_ENABLED, settings
from app.core.security import (
    COOKIE_NAME,
    authenticate,
    check_csrf,
    check_recovery_code,
    create_user,
    current_user,
    end_session,
    hash_password,
    new_recovery_code,
    sign_up,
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


def _can_sign_up(db: Session) -> bool:
    """Only after the owner exists, so a stranger is never the first user of a new server."""
    return settings.allow_signup and db.scalar(select(User.id).where(User.role == "admin").limit(1)) is not None


def _set_session(db: Session, user: User, response: Response) -> str:
    token, expires = start_session(db, user)
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="strict", secure=settings.cookie_secure,
                        max_age=settings.session_hours * 3600, path="/")
    return expires.isoformat()


def _replace_password(db: Session, user: User, password: str, response: Response) -> str:
    """Save the password, sign out every device, then sign in this one."""
    try:
        user.password_hash = hash_password(password)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    user.must_change_password, user.failed_attempts, user.locked_until = 0, 0, None
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    db.commit()
    return _set_session(db, user, response)


@public.get("/brokers")
def brokers():
    """Public names and links, so the sign-in window can lead to a broker's own TMS page."""
    return broker_list()


@public.get("/auth/status")
def auth_status(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    return {"authenticated": user is not None, "username": user.username if user else None,
            "role": user.role if user else None,
            "must_change_password": bool(user and user.must_change_password),
            "user_exists": (db.scalar(select(func.count(User.id))) or 0) > 0,
            "can_sign_up": _can_sign_up(db), "practice_only": settings.allow_signup,
            "can_create_user": _can_create_first_user(request, db), "demo": settings.demo_mode}


@public.post("/auth/login")
def login(req: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    check_csrf(request)
    user = authenticate(db, req.username, req.password)
    return {"username": user.username, "expires_at": _set_session(db, user, response)}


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
    return {"status": "password_changed", "expires_at": _replace_password(db, user, req.new_password, response)}


class SignUpRequest(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.\-]{2,31}$")
    password: str = Field(min_length=10, max_length=256)


@public.post("/auth/signup", status_code=201)
def create_account(req: SignUpRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    check_csrf(request)
    if not _can_sign_up(db):
        raise HTTPException(403, "Sign-up is closed on this server")
    try:
        user, code = sign_up(db, req.username, req.password)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    _set_session(db, user, response)
    return {"username": user.username, "recovery_code": code}


class RecoverRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    recovery_code: str = Field(min_length=1, max_length=64)
    new_password: str = Field(min_length=10, max_length=256)


@public.post("/auth/recover")
def recover(req: RecoverRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Set a new password with the recovery code. Each code works once; a new one is returned."""
    check_csrf(request)
    user = check_recovery_code(db, req.username, req.recovery_code)
    _replace_password(db, user, req.new_password, response)
    return {"username": user.username, "recovery_code": new_recovery_code(db, user)}


class ConfirmRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)


def _confirmed_user(req: ConfirmRequest, request: Request, db: Session) -> User:
    check_csrf(request)
    user = current_user(request, db)
    if user is None:
        raise HTTPException(401, "Not authenticated")
    if not verify_password(req.current_password, user.password_hash):
        raise HTTPException(403, "Current password is incorrect")
    return user


@public.post("/auth/recovery-code")
def replace_recovery_code(req: ConfirmRequest, request: Request, db: Session = Depends(get_db)):
    return {"recovery_code": new_recovery_code(db, _confirmed_user(req, request, db))}


@public.post("/auth/delete-account", status_code=204)
def delete_account(req: ConfirmRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Remove the account and everything personal in it (the database cascades from the user)."""
    user = _confirmed_user(req, request, db)
    if user.role == "admin":
        raise HTTPException(409, "The owner's login can't be deleted here")
    db.execute(delete(User).where(User.id == user.id))
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/")


@public.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    check_csrf(request)
    end_session(db, request.cookies.get(COOKIE_NAME))
    response.delete_cookie(COOKIE_NAME, path="/")
