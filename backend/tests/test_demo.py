import re

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import demo
from app.core import config
from app.core.config import settings
from app.database.session import Base, SessionLocal, engine
from app.demo import READ_ONLY_POSTS, RateLimiter
from app.main import create_app
from app.models import PriceBar

WRITE = {"POST", "PUT", "PATCH", "DELETE"}


@pytest.fixture()
def demo_client(monkeypatch):
    """A demo server as a stranger sees it: no cookie and no login."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    object.__setattr__(settings, "demo_mode", True)
    monkeypatch.setattr(demo, "LIMITS", {"api": (10_000, 10_000), "calculation": (10_000, 10_000)})
    try:
        with TestClient(create_app()) as c:
            c.headers["X-Requested-With"] = "hub"
            yield c
    finally:
        object.__setattr__(settings, "demo_mode", False)


def _counts():
    with SessionLocal() as db:
        return {n: db.scalar(select(func.count()).select_from(t)) for n, t in Base.metadata.tables.items()}


def test_every_page_has_data_without_signing_in(demo_client):
    status = demo_client.get("/api/auth/status").json()
    assert status["authenticated"] is True and status["demo"] is True and status["username"] == "demo"
    assert len(demo_client.get("/api/portfolio").json()["holdings"]) == 4
    assert len(demo_client.get("/api/watchlist").json()) == 3
    accounts = demo_client.get("/api/paper/accounts").json()
    assert {a["market"] for a in accounts} == {"NP", "IN", "US"} and all(a["positions"] for a in accounts)
    assert demo_client.get("/api/alerts/events").json()["events"]
    assert len(demo_client.get("/api/alerts/rules").json()) == 3
    assert len(demo_client.get("/api/history/signals").json()["rows"]) == 9
    assert demo_client.get("/api/reports/daily/NP.html").status_code == 200


def test_calculations_work_and_change_nothing(demo_client):
    before = _counts()
    body = {"market": "NP", "symbol": "DEMO-NPBANK", "strategy": "sma_crossover"}
    assert len(demo_client.post("/api/scanner", json={"market": "NP"}).json()) == 3
    assert demo_client.post("/api/backtest", json=body).status_code == 200
    assert demo_client.post("/api/backtest/portfolio", json={"market": "NP", "strategy": "sma_crossover"}).status_code == 200
    answer = demo_client.post("/api/assistant/ask", json={"question": "risk of my portfolio"})
    assert answer.status_code == 200 and "4 holdings" in answer.json()["answer"]
    assert _counts() == before


def _routes(router):
    for r in router.routes:
        if isinstance(r, APIRoute):
            yield r
        elif getattr(r, "original_router", None) is not None:
            yield from _routes(r.original_router)


def test_every_write_route_is_refused(demo_client):
    before = _counts()
    refused = set()
    for route in _routes(demo_client.app):
        path = re.sub(r"\{[^}]*\}", "1", route.path)
        path = path if path.startswith("/api") else "/api" + path
        for method in route.methods & WRITE:
            if path in READ_ONLY_POSTS:
                continue
            for variant in (path, path + "/", path.replace("/api/", "/api//", 1), path.upper()):
                r = demo_client.request(method, variant, json={})
                assert r.status_code in (403, 405), (method, variant, r.status_code)
            assert "view-only" in demo_client.request(method, path, json={}).json()["detail"]
            refused.add(path)
    assert {"/api/auth/login", "/api/auth/password", "/api/import/csv", "/api/portfolio/holdings", "/api/ml/train"} <= refused
    assert len(refused) >= 20
    assert _counts() == before


def test_large_requests_and_api_docs_are_refused(demo_client):
    assert demo_client.post("/api/assistant/ask", json={"question": "x" * 20_000}).status_code == 413
    assert demo_client.post("/api/scanner", content=iter([b"{}"])).status_code == 413  # no declared length
    assert demo_client.get("/docs").status_code == 404 and demo_client.get("/openapi.json").status_code == 404


def test_rate_limit_per_visitor_and_in_total():
    now = [0.0]
    limiter = RateLimiter({"calculation": (2, 3)}, clock=lambda: now[0])
    assert [limiter.allow("a", "calculation") for _ in range(3)] == [True, True, False]
    assert [limiter.allow("b", "calculation") for _ in range(2)] == [True, False]  # total reached
    now[0] = 61
    assert limiter.allow("a", "calculation")


def test_busy_demo_answers_429_but_health_check_still_works(demo_client, monkeypatch):
    monkeypatch.setattr(RateLimiter, "allow", lambda *a: False)
    r = demo_client.get("/api/markets")
    assert r.status_code == 429 and r.headers["retry-after"] == "60"
    assert demo_client.get("/api/health").status_code == 200


def test_seeding_again_refreshes_prices_without_duplicates(demo_client):
    before = _counts()
    with SessionLocal() as db:
        demo.seed(db)
        assert db.scalar(select(func.max(PriceBar.date)))
    assert _counts() == before


def test_demo_never_uses_the_configured_database(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///real.db")
    assert config.Settings().database_url == "sqlite:///real.db"
    monkeypatch.setenv("DEMO_MODE", "true")
    first, second = config.Settings(), config.Settings()
    assert first.demo_mode and "real.db" not in first.database_url and first.database_url != second.database_url


def test_normal_mode_still_needs_a_login(anon_client):
    assert anon_client.get("/api/portfolio").status_code == 401
    assert anon_client.get("/api/auth/status").json() == {
        "authenticated": False, "username": None, "role": None, "must_change_password": False,
        "user_exists": True, "can_create_user": False, "can_sign_up": False, "practice_only": False, "demo": False}


def test_dashboard_is_served_next_to_the_api(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<p>dashboard</p>")
    (tmp_path / "assets" / "a-123.js").write_text("1")
    object.__setattr__(settings, "static_dir", str(tmp_path))
    try:
        c = TestClient(create_app())
    finally:
        object.__setattr__(settings, "static_dir", "")
    page = c.get("/scanner")
    assert page.status_code == 200 and "dashboard" in page.text and page.headers["cache-control"] == "no-cache"
    assert page.headers["x-frame-options"] == "DENY"
    assert "immutable" in c.get("/assets/a-123.js").headers["cache-control"]
    assert c.get("/assets/missing.js").status_code == 404
    assert c.get("/api/health").json()["status"] == "ok" and c.get("/api/missing").status_code == 404
    assert "root:" not in c.get("/..%2f..%2fetc/passwd").text
