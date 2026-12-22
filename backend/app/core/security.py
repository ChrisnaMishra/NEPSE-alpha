"""Password hashing (scrypt, stdlib), server-side sessions and CSRF protection.

CSRF: the session cookie is SameSite=Strict, and every state-changing request must also
carry the header `X-Requested-With: hub`. Browsers cannot add custom headers to
cross-site requests without a CORS pre-flight, which our CORS policy rejects.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.models import AuthSession, User

COOKIE_NAME = "hub_session"
DEMO_USERNAME = "demo"
CSRF_HEADER = "X-Requested-With"
CSRF_VALUE = "hub"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
MAX_FAILED = 5
LOCK_MINUTES = 5
_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    if len(password) < 10:
        raise ValueError("Password must be at least 10 characters")
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    b64 = base64.b64encode
    return f"scrypt${_N}${_R}${_P}${b64(salt).decode()}${b64(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, dk = stored.split("$")
        if algo != "scrypt":
            return False
        calc = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
                              dklen=len(base64.b64decode(dk)))
        return hmac.compare_digest(calc, base64.b64decode(dk))
    except (ValueError, TypeError):
        return False


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    # SQLite returns naive datetimes; treat them as UTC.
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


def create_user(db: Session, username: str, password: str, role: str = "admin") -> User:
    username = username.strip()
    if not username or len(username) > 64:
        raise ValueError("Username must be 1-64 characters")
    if db.scalar(select(User).where(User.username == username)):
        raise ValueError("User already exists")
    user = User(username=username, password_hash=hash_password(password), role=role)
    db.add(user)
    db.commit()
    return user


def authenticate(db: Session, username: str, password: str) -> User:
    """Raises HTTPException(401/429). Same message for unknown user and bad password."""
    user = db.scalar(select(User).where(User.username == username.strip()))
    if user is not None and _aware(user.locked_until) and _aware(user.locked_until) > _now():
        raise HTTPException(429, "Too many failed attempts. Try again later.")
    if user is None or not verify_password(password, user.password_hash):
        if user is not None:
            user.failed_attempts += 1
            if user.failed_attempts >= MAX_FAILED:
                user.locked_until = _now() + timedelta(minutes=LOCK_MINUTES)
                user.failed_attempts = 0
            db.commit()
        raise HTTPException(401, "Invalid username or password")
    if not user.active:
        raise HTTPException(403, "This login is blocked. Ask the owner of the app.")
    user.failed_attempts, user.locked_until, user.last_login_at = 0, None, _now()
    db.commit()
    return user


def start_session(db: Session, user: User) -> tuple[str, datetime]:
    token = secrets.token_urlsafe(32)
    expires = _now() + timedelta(hours=settings.session_hours)
    db.add(AuthSession(user_id=user.id, token_hash=_hash_token(token), expires_at=expires))
    db.commit()
    return token, expires


def end_session(db: Session, token: str | None) -> None:
    if token:
        s = db.scalar(select(AuthSession).where(AuthSession.token_hash == _hash_token(token)))
        if s:
            db.delete(s)
            db.commit()


def current_user(request: Request, db: Session) -> User | None:
    if settings.demo_mode:
        return db.scalar(select(User).where(User.username == DEMO_USERNAME))
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    s = db.scalar(select(AuthSession).where(AuthSession.token_hash == _hash_token(token)))
    if s is None or _aware(s.expires_at) <= _now() or not s.user.active:
        return None
    return s.user


def check_csrf(request: Request) -> None:
    if request.method not in SAFE_METHODS and request.headers.get(CSRF_HEADER) != CSRF_VALUE:
        raise HTTPException(403, "Missing CSRF header")


def require_user(request: Request, db: Session = Depends(get_db)) -> User:
    check_csrf(request)
    user = current_user(request, db)
    if user is None:
        raise HTTPException(401, "Not authenticated")
    return user


def require_admin(user: User = Depends(require_user)) -> User:
    """Logins, and data shared by everyone (prices, calendars, models), belong to the owner."""
    if user.role != "admin":
        raise HTTPException(403, "Only the owner of the app can do this")
    return user
