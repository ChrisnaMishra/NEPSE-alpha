import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import open_signup
from app.core.config import settings
from app.database.session import Base, SessionLocal, engine
from app.main import create_app
from app.models import AuthSession, Holding, Instrument, PriceBar, User, UserSettings, WatchlistItem
from app.services.market_data import demo_data
from app.services.market_data.csv_provider import parse_csv
from app.services.market_data.simulator import generate
from app.services.market_data.storage import upsert_series

PW, PW2 = "a long password", "another long one"
OWNER = {"username": "boss", "password": "the owner password"}


@pytest.fixture()
def server(monkeypatch):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    object.__setattr__(settings, "allow_signup", True)
    monkeypatch.setattr(open_signup, "PER_MINUTE", dict.fromkeys(open_signup.PER_MINUTE, (10_000, 10_000)))
    monkeypatch.setattr(open_signup, "PER_HOUR", {"signup": (10_000, 10_000)})
    monkeypatch.setattr(demo_data, "DEMO", demo_data.DEMO[:2])  # fewer stocks, faster tests
    try:
        with TestClient(create_app(), base_url="http://localhost", client=("127.0.0.1", 5000)) as c:
            c.headers["X-Requested-With"] = "hub"
            yield c
    finally:
        object.__setattr__(settings, "allow_signup", False)


@pytest.fixture()
def owner(server):
    assert server.post("/api/auth/setup", json=OWNER).status_code == 201
    assert server.post("/api/auth/login", json=OWNER).status_code == 200
    return server


def person(server):
    return TestClient(server.app, headers={"X-Requested-With": "hub"})


def join(server, name, password=PW):
    c = person(server)
    r = c.post("/api/auth/signup", json={"username": name, "password": password})
    assert r.status_code == 201, r.text
    c.code = r.json()["recovery_code"]
    return c


def test_sign_up_is_closed_unless_turned_on(client):
    assert client.get("/api/auth/status").json()["can_sign_up"] is False
    assert client.post("/api/auth/signup", json={"username": "ram", "password": PW}).status_code == 403


def test_nobody_can_join_before_the_owner(server):
    assert server.get("/api/auth/status").json()["can_sign_up"] is False
    assert person(server).post("/api/auth/signup", json={"username": "ram", "password": PW}).status_code == 403


def test_a_new_person_is_signed_in_as_an_ordinary_user(owner):
    ram = join(owner, "Ram")
    s = ram.get("/api/auth/status").json()
    assert s["authenticated"] and s["username"] == "ram" and s["role"] == "member" and s["practice_only"]
    assert ram.get("/api/admin/users").status_code == 403
    assert re.fullmatch(r"([A-Z2-9]{5}-){3}[A-Z2-9]{5}", ram.code)
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.username == "ram"))
        assert PW not in u.password_hash and ram.code not in u.recovery_hash
    assert person(owner).post("/api/auth/login", json={"username": "RAM", "password": PW}).status_code == 200


@pytest.mark.parametrize("name", ["ram", "RAM", "BOSS", "admin", "demo", "ab", "a b c", "x" * 33, "<b>hi</b>", "-ram"])
def test_taken_reserved_and_odd_names_are_refused(owner, name):
    join(owner, "ram")
    assert person(owner).post("/api/auth/signup", json={"username": name, "password": PW}).status_code == 422


def test_short_password_and_missing_header_are_refused(owner):
    assert person(owner).post("/api/auth/signup", json={"username": "sita", "password": "short"}).status_code == 422
    assert TestClient(owner.app).post("/api/auth/signup", json={"username": "sita", "password": PW}).status_code == 403


def test_accounts_are_private_from_each_other(owner):
    ram, sita = join(owner, "ram"), join(owner, "sita")
    assert ram.post("/api/portfolio/import", json={"rows": [{"symbol": "SECRETCO", "quantity": 5, "avg_price": 9}]}).status_code == 200
    ram.post("/api/watchlist", json={"market": "NP", "symbol": "DEMO-NPBANK"})
    ram.patch("/api/me/settings", json={"broker_number": 58})
    holding = ram.get("/api/portfolio").json()["holdings"][0]["id"]
    for other in (sita, owner):
        assert other.get("/api/portfolio").json()["holdings"] == [] and other.get("/api/watchlist").json() == []
        assert other.get("/api/me/settings").json()["broker"] is None
        assert "SECRETCO" not in other.get("/api/instruments").text
        assert "SECRETCO" not in other.get("/api/export/holdings.csv").text
        assert other.delete(f"/api/portfolio/holdings/{holding}").status_code == 404
    assert "SECRETCO" in ram.get("/api/instruments").text


def test_recovery_code_works_once_and_signs_out_other_devices(owner):
    ram = join(owner, "ram")
    new = person(owner)
    body = {"username": "ram", "recovery_code": ram.code.lower().replace("-", " "), "new_password": PW2}
    assert new.post("/api/auth/recover", json={**body, "recovery_code": "WRONG"}).status_code == 401
    assert new.post("/api/auth/recover", json={**body, "username": "nobody"}).status_code == 401
    r = new.post("/api/auth/recover", json=body)
    assert r.status_code == 200 and r.json()["recovery_code"] != ram.code
    assert ram.get("/api/portfolio").status_code == 401 and new.get("/api/portfolio").status_code == 200
    assert person(owner).post("/api/auth/recover", json=body).status_code == 401
    assert person(owner).post("/api/auth/login", json={"username": "ram", "password": PW}).status_code == 401
    assert person(owner).post("/api/auth/login", json={"username": "ram", "password": PW2}).status_code == 200


def test_blocked_person_cannot_recover_and_owner_reset_cancels_the_code(owner):
    ram = join(owner, "ram")
    uid = next(u["id"] for u in owner.get("/api/admin/users").json() if u["username"] == "ram")
    body = {"username": "ram", "recovery_code": ram.code, "new_password": PW2}
    owner.patch(f"/api/admin/users/{uid}", json={"active": False})
    assert person(owner).post("/api/auth/recover", json=body).status_code == 401
    owner.patch(f"/api/admin/users/{uid}", json={"active": True})
    owner.post(f"/api/admin/users/{uid}/password", json={"password": "set by the owner"})
    assert person(owner).post("/api/auth/recover", json=body).status_code == 401


def test_new_code_from_settings_needs_the_password_and_replaces_the_old_one(owner):
    ram = join(owner, "ram")
    assert ram.post("/api/auth/recovery-code", json={"current_password": "wrong"}).status_code == 403
    code = ram.post("/api/auth/recovery-code", json={"current_password": PW}).json()["recovery_code"]
    body = {"username": "ram", "new_password": PW2}
    assert person(owner).post("/api/auth/recover", json={**body, "recovery_code": ram.code}).status_code == 401
    assert person(owner).post("/api/auth/recover", json={**body, "recovery_code": code}).status_code == 200


def test_deleting_an_account_removes_everything_personal(owner):
    ram = join(owner, "ram")
    ram.post("/api/portfolio/import", json={"rows": [{"symbol": "HRL", "quantity": 5, "avg_price": 9}]})
    ram.post("/api/watchlist", json={"market": "NP", "symbol": "DEMO-NPBANK"})
    ram.patch("/api/me/settings", json={"broker_number": 58})
    assert ram.post("/api/auth/delete-account", json={"current_password": "wrong"}).status_code == 403
    assert ram.post("/api/auth/delete-account", json={"current_password": PW}).status_code == 204
    assert ram.get("/api/portfolio").status_code == 401
    with SessionLocal() as db:
        assert [u.username for u in db.scalars(select(User))] == ["boss"]
        assert all(db.scalar(select(func.count()).select_from(t)) == 0 for t in (Holding, WatchlistItem, UserSettings))
        assert db.scalar(select(func.count()).select_from(AuthSession)) == 1
    assert owner.post("/api/auth/delete-account", json={"current_password": OWNER["password"]}).status_code == 409


def test_only_practice_prices_even_for_the_owner(owner):
    assert owner.get("/api/prices/NP/DEMO-NPBANK").json()["bars"]
    csv = generate("NP", "NABIL", days=100).bars.to_csv(index=False)
    r = owner.post("/api/import/csv", data={"market": "NP", "symbol": "NABIL"}, files={"file": ("a.csv", csv, "text/csv")})
    assert r.status_code == 403
    for path in ("/api/import/bulk", "/api/import/fundamentals", "/api/providers/alpha-vantage/refresh"):
        assert owner.post(path, json={}).status_code == 403
    with SessionLocal() as db, pytest.raises(ValueError, match="simulated"):
        upsert_series(db, parse_csv(csv.encode(), "NP", "NABIL", source_label="x"))
    with SessionLocal() as db:
        assert set(db.scalars(select(PriceBar.data_status).distinct())) == {"simulated"}


def test_server_does_not_start_on_a_database_with_real_prices(server):
    with SessionLocal() as db:
        inst = db.scalar(select(Instrument).limit(1))
        bar = db.scalar(select(PriceBar).where(PriceBar.instrument_id == inst.id).limit(1))
        bar.data_status = "imported"
        db.commit()
    with pytest.raises(RuntimeError, match="real prices"), TestClient(create_app()):
        pass


def test_limits(owner, monkeypatch):
    monkeypatch.setattr(open_signup, "PER_HOUR", {"signup": (2, 100)})
    monkeypatch.setattr(open_signup, "PER_MINUTE", {"api": (1000, 1000), "calculation": (1, 9), "password": (3, 9)})
    app = create_app()
    c = TestClient(app, headers={"X-Requested-With": "hub"})
    codes = [c.post("/api/auth/signup", json={"username": f"user{i}", "password": PW}).status_code for i in range(3)]
    assert codes == [201, 201, 429]
    codes = [c.post("/api/auth/login", json={"username": "nobody", "password": PW}).status_code for _ in range(4)]
    assert codes == [401, 401, 401, 429]
    big = c.post("/api/portfolio/import/preview", content=b"x", headers={"Content-Length": str(50 * 1024 * 1024)})
    assert big.status_code == 413
    assert c.get("/openapi.json").status_code == 404 and c.get("/api/health").status_code == 200
