import re

from app.core.companies import COMPANIES


def test_list_is_complete_and_clean():
    assert len(COMPANIES) >= 320
    assert all(re.fullmatch(r"[A-Z0-9]{2,12}", s) and c["name"] and c["sector"] for s, c in COMPANIES.items())
    sectors = {c["sector"] for c in COMPANIES.values()}
    assert len(sectors) == 13 and {"Hydropower", "Commercial Banks", "Mutual Fund"} <= sectors
    assert COMPANIES["NABIL"] == {"symbol": "NABIL", "name": "Nabil Bank Limited", "sector": "Commercial Banks"}
    assert not re.search("promot|debenture", " ".join(c["name"] for c in COMPANIES.values()), re.I)


def test_companies_can_be_watched_and_held_before_they_have_prices(client):
    r = client.get("/api/companies").json()
    assert len(r["companies"]) == len(COMPANIES) and not any(c["has_prices"] or c["watched"] for c in r["companies"])
    assert client.post("/api/watchlist", json={"market": "NP", "symbol": "nabil"}).status_code == 201
    assert client.post("/api/portfolio/holdings", json={"market": "NP", "symbol": "UPPER", "quantity": 5, "avg_price": 200}).status_code == 201
    assert client.post("/api/watchlist", json={"market": "NP", "symbol": "NOSUCH"}).status_code == 404
    assert client.post("/api/watchlist", json={"market": "IN", "symbol": "NABIL"}).status_code == 404
    assert [c["symbol"] for c in client.get("/api/companies").json()["companies"] if c["watched"]] == ["NABIL"]
    assert client.get("/api/watchlist").json()[0]["snapshot"] is None
    assert client.get("/api/portfolio").json()["holdings"][0]["sector"] == "Hydropower"


def test_imported_shares_get_their_real_name_and_sector(client):
    client.post("/api/portfolio/import", json={"rows": [{"symbol": "NABIL", "quantity": 5, "avg_price": 500}]})
    inst = client.get("/api/instruments?market=NP").json()[0]
    assert (inst["name"], inst["sector"]) == ("Nabil Bank Limited", "Commercial Banks")


def test_list_needs_a_login(anon_client):
    assert anon_client.get("/api/companies").status_code == 401
