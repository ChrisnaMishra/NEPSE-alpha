from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

import app.models  # noqa: F401  (register tables)
from app import demo, open_signup
from app.api.account_routes import admin as admin_router
from app.api.account_routes import router as account_router
from app.api.auth_routes import public
from app.api.routes import router
from app.api.tracking_routes import router as tracking_router
from app.core.config import settings
from app.dashboard import mount_dashboard
from app.database.session import Base, SessionLocal, check_schema, engine
from app.services.market_data.calendars import load_into_memory

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        check_schema()
    except SQLAlchemyError:  # unreachable database is reported by /api/health/ready
        logging.getLogger(__name__).warning("Database schema not checked")
    db = SessionLocal()
    try:
        load_into_memory(db)
    except Exception:  # tables may not exist yet before migrations; calendars stay empty
        logging.getLogger(__name__).warning("Holiday calendars not loaded")
    finally:
        db.close()
    stop_demo = demo.start() if settings.demo_mode else open_signup.start() if settings.allow_signup else None
    yield
    if stop_demo is not None:
        stop_demo.set()


def create_app(create_tables: bool = True) -> FastAPI:
    docs = {"docs_url": None, "redoc_url": None, "openapi_url": None} if settings.demo_mode or settings.allow_signup else {}
    app = FastAPI(title=settings.app_name, version="0.4.0", lifespan=lifespan, **docs,
                  description="Analysis, screening, backtesting and PAPER trading. Real-money execution is disabled.")
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type", "X-Requested-With"])
    if settings.demo_mode:
        demo.install(app)
    elif settings.allow_signup:
        open_signup.install(app)
    app.include_router(public)
    app.include_router(router)
    app.include_router(tracking_router)
    app.include_router(account_router)
    app.include_router(admin_router)
    if create_tables and settings.database_url.startswith("sqlite"):
        # Dev convenience for SQLite. PostgreSQL deployments use `alembic upgrade head`.
        Base.metadata.create_all(engine)
    if settings.static_dir:  # last, so it never hides an API route
        mount_dashboard(app, settings.static_dir)
    return app


app = create_app()
