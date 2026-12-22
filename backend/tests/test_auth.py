from fastapi.testclient import TestClient

from app.core.security import hash_password, verify_password
from tests.conftest import TEST_PASSWORD, TEST_USER


def test_password_hash_roundtrip_and_salt():
    h1, h2 = hash_password("long enough pw"), hash_password("long enough pw")
    assert h1 != h2 and h1.startswith("scrypt$")
    assert verify_password("long enough pw", h1)
    assert not verify_password("wrong password", h1)
    assert not verify_password("x", "garbage")


def test_short_password_rejected():
    import pytest
    with pytest.raises(ValueError):
        hash_password("short")


def test_protected_routes_need_login(anon_client):
    assert anon_client.get("/api/health").status_code == 200
    assert anon_client.get("/api/markets").status_code == 401
    assert anon_client.get("/api/auth/status").json() == {"authenticated": False, "username": None, "user_exists": True}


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


def test_second_user_creation_is_rejected_and_existing_multi_user_db_is_locked(client):
    import pytest
    from app.core.security import create_user
    from app.database.session import SessionLocal
    from app.models import User

    db = SessionLocal()
    with pytest.raises(ValueError, match="restricted to one trusted user"):
        create_user(db, "second", "another long password")
    db.add(User(username="legacy-second", password_hash=hash_password("another long password")))
    db.commit()
    db.close()
    assert client.get("/api/markets").status_code == 503
