import pytest
from fastapi.testclient import TestClient

from app.core.security import create_user, hash_password, verify_password
from app.database.session import SessionLocal
from tests.conftest import TEST_PASSWORD, TEST_USER


def test_password_hash_roundtrip_and_salt():
    h1, h2 = hash_password("long enough pw"), hash_password("long enough pw")
    assert h1 != h2 and h1.startswith("scrypt$")
    assert verify_password("long enough pw", h1)
    assert not verify_password("wrong password", h1)
    assert not verify_password("x", "garbage")


def test_short_password_rejected():
    with pytest.raises(ValueError):
        hash_password("short")


def test_protected_routes_need_login(anon_client):
    assert anon_client.get("/api/health").status_code == 200
    assert anon_client.get("/api/markets").status_code == 401
    assert anon_client.get("/api/auth/status").json() == {
        "authenticated": False, "username": None, "role": None, "must_change_password": False,
        "user_exists": True, "can_create_user": False, "can_sign_up": False, "practice_only": False, "demo": False}


def test_login_logout_cycle(anon_client):
    r = anon_client.post("/api/auth/login", json={"username": TEST_USER, "password": TEST_PASSWORD})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert anon_client.get("/api/markets").status_code == 200
    assert anon_client.post("/api/auth/logout").status_code == 204
    assert anon_client.get("/api/markets").status_code == 401


def test_wrong_password_and_lockout(anon_client):
    for _ in range(5):
        r = anon_client.post("/api/auth/login", json={"username": TEST_USER, "password": "nope"})
        assert r.status_code == 401
    r = anon_client.post("/api/auth/login", json={"username": TEST_USER, "password": TEST_PASSWORD})
    assert r.status_code == 429  # locked even with the right password
    r = anon_client.post("/api/auth/login", json={"username": "ghost", "password": "nope"})
    assert r.status_code == 401 and r.json()["detail"] == "Invalid username or password"


def test_csrf_header_required_for_writes(client):
    raw = TestClient(client.app, cookies=client.cookies)  # same session, no CSRF header
    assert raw.get("/api/markets").status_code == 200
    r = raw.post("/api/paper/accounts", json={"name": "x", "market": "NP"})
    assert r.status_code == 403
    assert client.post("/api/paper/accounts", json={"name": "x", "market": "NP"}).status_code == 201


def test_password_change_requires_current_password_and_revokes_old_sessions(client):
    bad = client.post("/api/auth/password", json={"current_password": "wrong password",
                                                   "new_password": "a much stronger password"})
    assert bad.status_code == 403
    short = client.post("/api/auth/password", json={"current_password": TEST_PASSWORD, "new_password": "short"})
    assert short.status_code == 422
    changed = client.post("/api/auth/password", json={"current_password": TEST_PASSWORD,
                                                       "new_password": "a much stronger password"})
    assert changed.status_code == 200, changed.text
    assert changed.json()["status"] == "password_changed"
    assert client.get("/api/markets").status_code == 200
    client.post("/api/auth/logout")
    old_login = client.post("/api/auth/login", json={"username": TEST_USER, "password": TEST_PASSWORD})
    assert old_login.status_code == 401
    new_login = client.post("/api/auth/login", json={"username": TEST_USER,
                                                     "password": "a much stronger password"})
    assert new_login.status_code == 200


def test_bad_cookie_rejected(anon_client):
    anon_client.cookies.set("hub_session", "forged")
    assert anon_client.get("/api/markets").status_code == 401


def test_second_user_can_be_created_without_disabling_first_user(client):
    db = SessionLocal()
    second = create_user(db, "second", "another long password")
    username = second.username
    db.close()
    assert username == "second"
    assert client.get("/api/markets").status_code == 200


def test_paper_accounts_are_isolated_between_users(client):
    created = client.post("/api/paper/accounts", json={"name": "private", "market": "NP"})
    assert created.status_code == 201, created.text
    account_id = created.json()["id"]

    db = SessionLocal()
    create_user(db, "second-user", "another long password")
    db.close()
    other = TestClient(client.app)
    other.headers["X-Requested-With"] = "hub"
    login = other.post("/api/auth/login", json={"username": "second-user", "password": "another long password"})
    assert login.status_code == 200, login.text
    assert other.get("/api/paper/accounts").json() == []
    assert other.get(f"/api/paper/accounts/{account_id}").status_code == 404
    assert other.get(f"/api/paper/accounts/{account_id}/orders").status_code == 404
    assert other.get(f"/api/export/paper-orders.csv?account_id={account_id}").status_code == 404


def test_holdings_watchlist_and_alerts_are_isolated_between_users(client):
    from app.models import Instrument

    db = SessionLocal()
    instrument = Instrument(market="NP", exchange="NEPSE", symbol="OWN1", name="Ownership Test", currency="NPR")
    db.add(instrument)
    db.commit()
    db.close()

    holding = client.post("/api/portfolio/holdings", json={
        "market": "NP", "symbol": "OWN1", "quantity": 10, "avg_price": 100
    })
    watch = client.post("/api/watchlist", json={"market": "NP", "symbol": "OWN1", "note": "private"})
    alert = client.post("/api/alerts/rules", json={
        "market": "NP", "symbol": "OWN1", "kind": "price_above", "threshold": 120
    })
    assert holding.status_code == 201 and watch.status_code == 201 and alert.status_code == 201

    db = SessionLocal()
    create_user(db, "isolated-user", "another long password")
    db.close()
    other = TestClient(client.app)
    other.headers["X-Requested-With"] = "hub"
    login = other.post("/api/auth/login", json={"username": "isolated-user", "password": "another long password"})
    assert login.status_code == 200
    assert other.get("/api/portfolio").json()["holdings"] == []
    assert other.get("/api/watchlist").json() == []
    assert other.get("/api/alerts/rules").json() == []
    assert other.delete(f"/api/portfolio/holdings/{holding.json()['id']}").status_code == 404
    assert other.delete(f"/api/watchlist/{watch.json()['id']}").status_code == 404
    assert other.patch(f"/api/alerts/rules/{alert.json()['id']}", json={"active": False}).status_code == 404
    assert other.delete(f"/api/alerts/rules/{alert.json()['id']}").status_code == 404


def test_reports_scanner_analysts_and_assistant_use_only_own_data(client):
    from tests.test_api import upload

    upload(client, symbol="SHARED1")
    body = {"market": "NP", "symbol": "SHARED1"}
    assert client.post("/api/paper/accounts", json={"name": "secret account", "market": "NP"}).status_code == 201
    assert client.post("/api/portfolio/holdings", json={**body, "quantity": 10, "avg_price": 100}).status_code == 201
    assert client.post("/api/watchlist", json=body).status_code == 201
    assert client.post("/api/alerts/rules", json={**body, "kind": "price_above", "threshold": 0.01}).status_code == 201

    db = SessionLocal()
    create_user(db, "outsider", "another long password")
    db.close()
    other = TestClient(client.app)
    other.headers["X-Requested-With"] = "hub"
    assert other.post("/api/auth/login", json={"username": "outsider", "password": "another long password"}).status_code == 200

    def personal(c):
        report = c.get("/api/reports/daily/NP").json()
        scan = c.post("/api/scanner", json={"market": "NP", "watchlist_only": True}).json()
        answer = c.post("/api/assistant/ask", json={"question": "risk of my portfolio"}).json()["answer"]
        return (len(report["paper_accounts"]), len(report["alerts"]), len(scan), "no holdings" in answer,
                "secret account" in c.get("/api/reports/daily/NP.html").text)

    assert personal(client) == (1, 1, 1, False, True)
    assert personal(other) == (0, 0, 0, True, False)
    mine, theirs = (c.get("/api/analysts/NP/SHARED1").json() for c in (client, other))
    assert mine["agents"] != theirs["agents"]  # the portfolio role sees a 100% weight only for the owner


def _browser(app, address="127.0.0.1", site="127.0.0.1:8000", **headers):
    return TestClient(app, base_url=f"http://{site}", client=(address, 5000),
                      headers={"X-Requested-With": "hub", **headers})


def test_first_login_can_be_created_once_and_only_on_this_computer(anon_client):
    from app.models import User

    app, new = anon_client.app, {"username": "owner", "password": "a long password"}
    here = _browser(app)
    assert here.post("/api/auth/setup", json=new).status_code == 403  # a login already exists
    db = SessionLocal()
    db.query(User).delete()
    db.commit()
    db.close()
    for other in (_browser(app, address="192.168.1.20"), _browser(app, site="evil.example"),
                  _browser(app, **{"X-Forwarded-For": "8.8.8.8"})):
        assert other.get("/api/auth/status").json()["can_create_user"] is False
        assert other.post("/api/auth/setup", json=new).status_code == 403
    assert _browser(app, **{"X-Requested-With": "no"}).post("/api/auth/setup", json=new).status_code == 403
    assert here.post("/api/auth/setup", json={**new, "password": "short"}).status_code == 422
    assert here.post("/api/auth/setup", json={**new, "username": "  "}).status_code == 422
    assert here.get("/api/auth/status").json()["can_create_user"] is True
    assert here.post("/api/auth/setup", json=new).status_code == 201
    assert here.post("/api/auth/login", json=new).status_code == 200
    assert here.post("/api/auth/setup", json={**new, "username": "second"}).status_code == 403
