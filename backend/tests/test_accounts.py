import re

import pytest
from fastapi.testclient import TestClient

from app.core.brokers import BROKERS, OWN_TMS, broker_list
from app.database.session import SessionLocal
from app.models import User
from tests.test_api import upload

FIRST, SECOND = "first long password", "second long password"


def _login(app, username, password):
    c = TestClient(app, headers={"X-Requested-With": "hub"})
    return c, c.post("/api/auth/login", json={"username": username, "password": password})


@pytest.fixture()
def member(client):
    r = client.post("/api/admin/users", json={"username": "sita", "password": FIRST})
    assert r.status_code == 201 and r.json()["role"] == "member"
    c, login = _login(client.app, "sita", FIRST)
    assert login.status_code == 200
    c.user_id = r.json()["id"]
    return c


def test_broker_links_go_to_nepse_or_the_brokers_own_system():
    assert len(broker_list()) == len(BROKERS) >= 85
    for b in broker_list():
        shared = re.fullmatch(r"https://tms\d{2,3}\.nepsetms\.com\.np/login", b["tms_url"] or "")
        assert shared or b["number"] == 78 or b["tms_url"] == OWN_TMS[b["number"]], b
    assert set(OWN_TMS) <= set(BROKERS) and all(u.startswith("https://") for u in OWN_TMS.values())
    by_number = {b["number"]: b for b in broker_list()}
    assert by_number[1]["tms_url"] == "https://tms01.nepsetms.com.np/login"
    assert by_number[58]["tms_url"] == "https://x.naasasecurities.com.np/login"
    assert by_number[78]["tms_url"] is None  # no working address


def test_settings_are_saved_per_user(client, member):
    empty = {"broker": None, "notify_browser": False, "notify_kinds": None, "quiet_start": None, "quiet_end": None, "email": None}
    assert client.get("/api/me/settings").json() == empty
    assert client.patch("/api/me/settings", json={"broker_number": 45}).json()["broker"]["tms_url"].startswith("https://tms45.")
    saved = client.patch("/api/me/settings", json={"notify_browser": True, "notify_kinds": ["signal_buy"], "quiet_start": 22,
                                                   "quiet_end": 6, "email": "me@example.com"}).json()
    assert saved["broker"]["number"] == 45 and saved["notify_browser"] is True and saved["quiet_start"] == 22  # broker kept
    assert client.get("/api/me/settings").json() == saved
    assert member.get("/api/me/settings").json() == empty
    assert client.patch("/api/me/settings", json={"broker_number": None}).json()["broker"] is None
    for bad in ({"broker_number": 2}, {"notify_kinds": ["x"]}, {"quiet_start": 3}, {"quiet_start": 24, "quiet_end": 1}, {"email": "no"}):
        assert client.patch("/api/me/settings", json=bad).status_code == 422, bad


def test_owner_controls_who_can_sign_in(client, member):
    assert member.get("/api/auth/status").json()["must_change_password"] is True
    assert member.post("/api/auth/password", json={"current_password": FIRST, "new_password": SECOND}).status_code == 200
    assert member.get("/api/auth/status").json()["must_change_password"] is False
    url = f"/api/admin/users/{member.user_id}"
    assert client.patch(url, json={"active": False}).json()["active"] is False
    assert member.get("/api/portfolio").status_code == 401  # signed out at once
    assert _login(client.app, "sita", SECOND)[1].status_code == 403
    assert _login(client.app, "sita", "wrong password")[1].status_code == 401  # does not reveal the block
    client.patch(url, json={"active": True})
    again, r = _login(client.app, "sita", SECOND)
    assert r.status_code == 200
    assert client.post(url + "/password", json={"password": FIRST}).json()["must_change_password"] is True
    assert again.get("/api/portfolio").status_code == 401
    assert _login(client.app, "sita", SECOND)[1].status_code == 401
    assert _login(client.app, "sita", FIRST)[1].status_code == 200


def test_owner_cannot_lock_themselves_out(client):
    me = client.get("/api/admin/users").json()[0]
    assert client.patch(f"/api/admin/users/{me['id']}", json={"active": False}).status_code == 409
    assert client.post(f"/api/admin/users/{me['id']}/password", json={"password": FIRST}).status_code == 409


def test_passwords_are_never_shown(client, member):
    listing = client.get("/api/admin/users")
    assert [u["username"] for u in listing.json()] == ["tester", "sita"]
    assert "scrypt" not in listing.text and "hash" not in listing.text and FIRST not in listing.text
    db = SessionLocal()
    assert FIRST not in db.query(User).filter_by(username="sita").one().password_hash
    db.close()


def test_members_cannot_manage_logins_or_shared_data(client, member):
    upload(client, symbol="SHARED2")
    files = {"file": ("x.csv", b"date,close\n", "text/csv")}
    calls = [("get", "/admin/users", {}), ("post", "/admin/users", {"json": {"username": "x", "password": FIRST}}),
             ("patch", "/admin/users/1", {"json": {"active": False}}), ("post", "/admin/users/1/password", {"json": {"password": FIRST}}),
             ("post", "/import/csv", {"data": {"market": "NP", "symbol": "X"}, "files": files}),
             ("post", "/import/bulk", {"data": {"market": "NP"}, "files": files}),
             ("post", "/import/fundamentals", {"data": {"market": "NP", "source": "s"}, "files": files}),
             ("post", "/holidays/NP/import", {"files": files}), ("delete", "/holidays/NP/1", {}),
             ("post", "/corporate-actions", {"json": {}}), ("delete", "/corporate-actions/1", {}),
             ("post", "/providers/alpha-vantage/refresh", {"json": {"symbols": ["A"]}}), ("post", "/ml/train", {"json": {"market": "NP"}}),
             ("post", "/ml/models/1/retire", {}), ("post", "/history/record", {"json": {}}),
             ("post", "/history/backfill", {"json": {"market": "NP"}})]
    for method, path, kwargs in calls:
        assert getattr(member, method)("/api" + path, **kwargs).status_code == 403, path
    # Their own data still works, and new prices trigger their alerts too.
    assert member.post("/api/watchlist", json={"market": "NP", "symbol": "SHARED2"}).status_code == 201
    member.post("/api/alerts/rules", json={"market": "NP", "symbol": "SHARED2", "kind": "price_above", "threshold": 0.01})
    db = SessionLocal()
    from app.models import AlertEvent
    db.query(AlertEvent).delete()
    db.commit()
    db.close()
    upload(client, symbol="SHARED2")
    assert len(member.get("/api/alerts/events").json()["events"]) == 1
    assert client.get("/api/alerts/events").json()["events"] == []


def test_broker_list_is_open_before_sign_in_but_settings_are_not(anon_client):
    r = anon_client.get("/api/brokers")
    assert r.status_code == 200 and len(r.json()) == len(BROKERS)
    assert all(set(b) == {"number", "name", "tms_url"} for b in r.json())
    assert anon_client.get("/api/me/settings").status_code == 401
