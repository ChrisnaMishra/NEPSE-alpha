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
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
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
RESERVED_NAMES = {DEMO_USERNAME, "admin", "administrator", "owner", "support", "nepse", "nepsealpha", "sebon", "system"}
_CODE_LETTERS = "ABCDEFGHJKMNPQRSTVWXYZ23456789"  # no 0/O, 1/I/L or U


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


def sign_up(db: Session, username: str, password: str) -> tuple[User, str]:
    """A new private account. Names are stored in lower case, so nobody can imitate 'Ram' with 'ram'."""
    username = username.strip().lower()
    taken = db.scalar(select(User.id).where(func.lower(User.username) == username))
    if username in RESERVED_NAMES or taken is not None:
        raise ValueError("This username is taken. Please choose another.")
    try:
        user = create_user(db, username, password, role="member")
    except IntegrityError as exc:  # two people chose it at the same moment
        db.rollback()
        raise ValueError("This username is taken. Please choose another.") from exc
    return user, new_recovery_code(db, user)


def _hash_code(code: str) -> str:
    return _hash_token("".join(c for c in code.upper() if c.isalnum()))


def new_recovery_code(db: Session, user: User) -> str:
    """Shown once; only its hash is kept. About 98 random bits, so a fast hash is enough."""
    code = "-".join("".join(secrets.choice(_CODE_LETTERS) for _ in range(5)) for _ in range(4))
    user.recovery_hash = _hash_code(code)
    db.commit()
    return code


def check_recovery_code(db: Session, username: str, code: str) -> User:
    user = _find(db, username)
    if user is None or not user.active or not user.recovery_hash or not hmac.compare_digest(
            user.recovery_hash, _hash_code(code)):
        raise HTTPException(401, "The username and recovery code do not match.")
    return user


def _find(db: Session, username: str) -> User | None:
    name = username.strip()
    return (db.scalar(select(User).where(User.username == name))
            or db.scalar(select(User).where(User.username == name.lower())))


def authenticate(db: Session, username: str, password: str) -> User:
    """Raises HTTPException(401/429). Same message for unknown user and bad password."""
    user = _find(db, username)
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
