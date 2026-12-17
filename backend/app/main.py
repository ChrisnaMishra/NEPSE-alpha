from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models  # noqa: F401  (register tables)
from app.api.routes import router
from app.core.config import settings
from app.database.session import Base, engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def create_app(create_tables: bool = True) -> FastAPI:
    app = FastAPI(title=settings.app_name, version="0.1.0",
                  description="Analysis, screening, backtesting and PAPER trading. Real-money execution is disabled.")
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type"])
    app.include_router(router)
    if create_tables and settings.database_url.startswith("sqlite"):
        # Dev convenience for SQLite. PostgreSQL deployments use `alembic upgrade head`.
        Base.metadata.create_all(engine)
    return app


app = create_app()
