import os
import sys
import tempfile
from pathlib import Path

# CI sets TEST_DATABASE_URL to run the suite against PostgreSQL; locally a temp SQLite file is used.
_tmp = Path(tempfile.mkdtemp()) / "test.db"
os.environ["MODEL_DIR"] = str(Path(tempfile.mkdtemp()) / "models")
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp.as_posix()}"
sys.path.insert(0, str(Path(__file__).absolute().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.markets import MARKETS, set_holidays  # noqa: E402
from app.core.security import create_user  # noqa: E402
from app.database.session import Base, SessionLocal, engine  # noqa: E402
from app.main import create_app  # noqa: E402

TEST_USER, TEST_PASSWORD = "tester", "correct horse battery"


@pytest.fixture()
def anon_client():
    """Fresh database with one user, not logged in."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    for m in MARKETS:
        set_holidays(m, [])  # in-memory calendar must not leak between tests
    db = SessionLocal()
    create_user(db, TEST_USER, TEST_PASSWORD)
    db.close()
    with TestClient(create_app()) as c:
        c.headers["X-Requested-With"] = "hub"
        yield c


@pytest.fixture()
def client(anon_client):
    r = anon_client.post("/api/auth/login", json={"username": TEST_USER, "password": TEST_PASSWORD})
    assert r.status_code == 200, r.text
    return anon_client
