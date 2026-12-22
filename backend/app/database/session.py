from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    pass


def make_engine(url: str):
    kwargs = {"future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _):  # enforce foreign keys in SQLite
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
    return engine


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def check_schema(bind=None) -> None:
    """Stop with a clear instruction when an existing database is older than the code.

    `create_all` adds missing tables but never missing columns, so without this check an
    un-migrated database starts normally and then fails on individual pages.
    """
    insp = inspect(bind or engine)
    existing = set(insp.get_table_names())
    outdated = sorted(
        f"{name}.{col}"
        for name, table in Base.metadata.tables.items() if name in existing
        for col in set(table.columns.keys()) - {c["name"] for c in insp.get_columns(name)}
    )
    if outdated:
        steps = "alembic upgrade head" if "alembic_version" in existing else "alembic stamp 0004, then alembic upgrade head"
        raise RuntimeError(f"The database is older than this version of the app (missing {', '.join(outdated)}). "
                           f"Back it up, then run this in the backend folder: {steps}")


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
