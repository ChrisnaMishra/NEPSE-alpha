import tempfile
from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from alembic import command
from app.database.session import Base

BACKEND = Path(__file__).absolute().parents[1]


def test_alembic_upgrade_matches_models():
    db = Path(tempfile.mkdtemp()) / "m.db"
    url = f"sqlite:///{db.as_posix()}"
    import app.core.config as cfg
    c = Config(str(BACKEND / "alembic.ini"))
    c.set_main_option("script_location", str(BACKEND / "alembic"))
    # env.py reads settings.database_url; override via attribute on a fresh Settings
    original = cfg.settings.database_url
    object.__setattr__(cfg.settings, "database_url", url)
    try:
        command.upgrade(c, "head")
        tables = set(inspect(create_engine(url)).get_table_names()) - {"alembic_version"}
        assert tables == set(Base.metadata.tables)
        command.downgrade(c, "base")
    finally:
        object.__setattr__(cfg.settings, "database_url", original)


def test_ownership_migration_assigns_legacy_rows_to_the_only_user():
    db = Path(tempfile.mkdtemp()) / "legacy.db"
    url = f"sqlite:///{db.as_posix()}"
    import app.core.config as cfg
    c = Config(str(BACKEND / "alembic.ini"))
    c.set_main_option("script_location", str(BACKEND / "alembic"))
    original = cfg.settings.database_url
    object.__setattr__(cfg.settings, "database_url", url)
    engine = create_engine(url)
    try:
        command.upgrade(c, "0004")
        Base.metadata.create_all(engine, tables=[Base.metadata.tables["users"]])
        with engine.begin() as conn:
            conn.execute(text("""INSERT INTO users (id, username, password_hash, role, failed_attempts, created_at)
                                 VALUES (1, 'legacy-owner', 'not-a-login-hash', 'admin', 0, '2026-01-01 00:00:00')"""))
            conn.execute(text("""INSERT INTO instruments (id, market, exchange, symbol, name, currency, is_index)
                                 VALUES (1, 'NP', 'NEPSE', 'LEGACY', 'Legacy test', 'NPR', 0)"""))
            conn.execute(text("""INSERT INTO holdings (id, instrument_id, quantity, avg_price, created_at)
                                 VALUES (1, 1, 10, 100, '2026-01-01 00:00:00')"""))
            conn.execute(text("""INSERT INTO watchlist (id, instrument_id, note, created_at)
                                 VALUES (1, 1, 'legacy note', '2026-01-01 00:00:00')"""))
            conn.execute(text("""INSERT INTO paper_accounts
                (id, name, market, currency, initial_cash, cash, realized_pnl, fees_paid, created_at)
                VALUES (1, 'legacy paper', 'NP', 'NPR', 10000, 10000, 0, 0, '2026-01-01 00:00:00')"""))
            conn.execute(text("""INSERT INTO alert_rules
                (id, instrument_id, kind, threshold, note, active, created_at)
                VALUES (1, 1, 'price_above', 120, 'legacy alert', 1, '2026-01-01 00:00:00')"""))
        command.upgrade(c, "head")
        with engine.connect() as conn:
            for table in ("holdings", "watchlist", "paper_accounts", "alert_rules"):
                assert conn.execute(text(f"SELECT user_id FROM {table} WHERE id = 1")).scalar_one() == 1
    finally:
        engine.dispose()
        object.__setattr__(cfg.settings, "database_url", original)
