import tempfile
from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, inspect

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
