"""Each user's own settings, the broker list, and the owner's control of logins."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.brokers import BROKERS, broker_list, tms_url
from app.core.security import create_user, hash_password, require_admin, require_user
from app.database.session import get_db
from app.models import AuthSession, User, UserSettings
from app.services.tracking.alerts import KINDS

router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])
admin = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])


# ---------- own settings ----------
class SettingsPatch(BaseModel):
    """Only the fields that are sent are changed; null clears one."""
    broker_number: int | None = None
    notify_browser: bool = False
    notify_kinds: list[str] | None = Field(None, max_length=20)
    quiet_start: int | None = Field(None, ge=0, le=23)
    quiet_end: int | None = Field(None, ge=0, le=23)
    email: str | None = Field(None, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

    @field_validator("broker_number")
    @classmethod
    def known_broker(cls, v):
        if v is not None and v not in BROKERS:
            raise ValueError("Unknown broker number")
        return v

    @field_validator("notify_kinds")
    @classmethod
    def known_kinds(cls, v):
        if v is not None and set(v) - set(KINDS):
            raise ValueError("Unknown alert type")
        return v

    @model_validator(mode="after")
    def both_quiet_hours(self):
        if (self.quiet_start is None) != (self.quiet_end is None):
            raise ValueError("Set both quiet hours, or neither")
        return self


def _settings(s: UserSettings) -> dict:
    name = BROKERS[s.broker_number] if s.broker_number in BROKERS else None
    return {"broker": {"number": s.broker_number, "name": name, "tms_url": tms_url(s.broker_number)} if name else None,
            "notify_browser": bool(s.notify_browser), "notify_kinds": s.notify_kinds,
            "quiet_start": s.quiet_start, "quiet_end": s.quiet_end, "email": s.email}


@router.get("/brokers")
def brokers():
    return broker_list()


@router.get("/me/settings")
def my_settings(user: User = Depends(require_user), db: Session = Depends(get_db)):
    return _settings(db.get(UserSettings, user.id) or UserSettings(user_id=user.id, notify_browser=0))


@router.patch("/me/settings")
def save_my_settings(req: SettingsPatch, user: User = Depends(require_user), db: Session = Depends(get_db)):
    s = db.get(UserSettings, user.id)
    if s is None:
        s = UserSettings(user_id=user.id, notify_browser=0)
        db.add(s)
    for field, value in req.model_dump(exclude_unset=True).items():
        setattr(s, field, int(value) if isinstance(value, bool) else value)
    db.commit()
    return _settings(s)


# ---------- logins (owner only) ----------
class NewUser(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=10, max_length=256)


class UserActive(BaseModel):
    active: bool


class PasswordReset(BaseModel):
    password: str = Field(min_length=10, max_length=256)


def _user(u: User) -> dict:
    return {"id": u.id, "username": u.username, "role": u.role, "active": bool(u.active),
            "must_change_password": bool(u.must_change_password), "created_at": u.created_at.isoformat(),
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None}


def _other(db: Session, user_id: int, me: User) -> User:
    if user_id == me.id:
        raise HTTPException(409, "You can't do this to your own login. Use Change password in Settings instead.")
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "User not found")
    return u


def _sign_out(db: Session, user_id: int) -> None:
    db.execute(delete(AuthSession).where(AuthSession.user_id == user_id))


@admin.get("/users")
def list_users(db: Session = Depends(get_db)):
    return [_user(u) for u in db.scalars(select(User).order_by(User.id))]


@admin.post("/users", status_code=201)
def add_user(req: NewUser, db: Session = Depends(get_db)):
    """The owner knows this first password, so the user is asked to change it."""
    try:
        u = create_user(db, req.username, req.password, role="member")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    u.must_change_password = 1
    db.commit()
    return _user(u)


@admin.patch("/users/{user_id}")
def set_user_active(user_id: int, req: UserActive, me: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = _other(db, user_id, me)
    u.active = int(req.active)
    if not req.active:
        _sign_out(db, u.id)
    db.commit()
    return _user(u)


@admin.post("/users/{user_id}/password")
def reset_password(user_id: int, req: PasswordReset, me: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = _other(db, user_id, me)
    u.password_hash, u.must_change_password = hash_password(req.password), 1
    u.failed_attempts, u.locked_until, u.recovery_hash = 0, None, None
    _sign_out(db, u.id)
    db.commit()
    return _user(u)
