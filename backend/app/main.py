from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

import app.models  # noqa: F401  (register tables)
from app.api.auth_routes import public
from app.api.routes import router
from app.api.tracking_routes import router as tracking_router
from app.core.config import settings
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
    yield


def create_app(create_tables: bool = True) -> FastAPI:
    app = FastAPI(title=settings.app_name, version="0.4.0", lifespan=lifespan,
                  description="Analysis, screening, backtesting and PAPER trading. Real-money execution is disabled.")
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type", "X-Requested-With"])
    app.include_router(public)
    app.include_router(router)
    app.include_router(tracking_router)
    if create_tables and settings.database_url.startswith("sqlite"):
        # Dev convenience for SQLite. PostgreSQL deployments use `alembic upgrade head`.
        Base.metadata.create_all(engine)
    return app


app = create_app()
