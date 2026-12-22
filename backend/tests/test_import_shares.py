import pytest

from app.services.portfolio.importer import ImportProblem, parse_table
from tests.test_api import upload

SHARES = (
    '"S.N","Scrip","Current Balance","Previous Closing Price","Value as of Previous Closing Price",'
    '"Last Transaction Price (LTP)","Value as of LTP"\n'
    '"1","NABIL","1,210.0","561.8","5618.00","561.8","5618.00"\n'
    '"2","HRL","10.0","877.0","8770.00","879.0","8770.00"\n'
    '"3","OLD","0.0","1","0","1","0"\n'
    '"Total :"," "," "," ","5618.00"," ","5618.00"\n'
)
WACC = '''S.N,Scrip Name,WACC Calculated Quantity,WACC Rate,Total Cost Of Capital,Last Modification Date
1,NABIL,1200,455.25,546300,2026-01-02
2,SOLD,50,100,5000,2025-01-02
'''


def _preview(client, *tables):
    return client.post("/api/portfolio/import/preview", json={"tables": list(tables)})


def test_meroshare_shares_and_wacc_are_combined_in_any_order(client):
    for tables in ((SHARES, WACC), (WACC, SHARES)):
        r = _preview(client, *tables).json()
        rows = {x["symbol"]: x for x in r["rows"]}
        assert set(rows) == {"NABIL", "HRL"}  # zero balance, total row and sold share left out
        assert rows["NABIL"]["quantity"] == 1210 and rows["NABIL"]["avg_price"] == 455.25
        assert rows["HRL"]["avg_price"] is None  # the closing price is never used as the cost
    assert client.get("/api/portfolio").json()["holdings"] == []  # a preview saves nothing


@pytest.mark.parametrize("text", [
    "Scrip\tCurrent Balance\tWACC\nNABIL\t10\t500.5",
    "\ufeffSymbol;Qty;Avg. Price\nNABIL;10;Rs. 500.5",
    "My holdings\nSymbol,CDS Total Balance,Total Cost\nNABIL - Nabil Bank Ltd,10,5005",
    "Security,Quantity,Avg Price\nnabil,4,500.5\nNABIL,6,500.5",
    "NABIL 10 500.5",
])
def test_other_layouts(text):
    assert parse_table(text)["rows"] == {"NABIL": {"quantity": 10, "avg_price": 500.5}}


@pytest.mark.parametrize("text", [
    "Scrip,Transaction Date,Credit Quantity,Debit Quantity,Balance\nNABIL,2026-01-01,10,,10",
    "Symbol,Buy/Sell,Quantity,Price\nNABIL,Buy,10,500",
    "PK\x03\x04\x00", "hello there my friend", "Scrip,Current Balance\n", "", "Name,Age\nA,1",
])
def test_wrong_tables_are_refused(text):
    with pytest.raises(ImportProblem):
        parse_table(text)


def test_bad_rows_are_reported_not_guessed():
    r = parse_table("Symbol,Quantity\nNABIL,-5\nHRL,abc\n<b>,3\nNICAD 85/86,7\nUPPER,1e5")
    assert list(r["rows"]) == ["NICAD8586"] and r["skipped"] == ["NABIL", "HRL", "<b>", "UPPER"]


def test_save_updates_without_duplicates_and_keeps_other_shares(client):
    upload(client)
    for q in (10, 20):
        client.post("/api/portfolio/holdings", json={"market": "NP", "symbol": "DEMO-NP1", "quantity": q, "avg_price": 50})
    body = {"rows": [{"symbol": "DEMO-NP1", "quantity": 40, "avg_price": 60}, {"symbol": "HRL", "quantity": 5, "avg_price": 800}]}
    assert client.post("/api/portfolio/import", json=body).json() == {"added": 1, "updated": 1}
    assert client.post("/api/portfolio/import", json=body).json() == {"added": 0, "updated": 2}
    h = {x["symbol"]: x for x in client.get("/api/portfolio").json()["holdings"]}
    assert len(h) == 2 and h["DEMO-NP1"]["quantity"] == 40 and h["HRL"]["last_price"] is None
    r = _preview(client, "HRL 6 800").json()
    assert r["rows"][0]["saved_quantity"] == 5 and r["not_in_list"] == ["DEMO-NP1"]


def test_shares_without_prices_do_not_count_as_a_loss_or_break_pages(client):
    upload(client)
    only_new = {"rows": [{"symbol": "HRL", "quantity": 5, "avg_price": 800}]}
    assert client.post("/api/portfolio/import", json=only_new).status_code == 200
    t = client.get("/api/portfolio").json()["totals_by_currency"]["NPR"]
    assert t["cost"] == 4000 and t["market_value"] is None and t["unrealized_pnl"] is None and t["unpriced"] == 1
    assert client.post("/api/assistant/ask", json={"question": "my portfolio"}).status_code == 200
    client.post("/api/portfolio/import", json={"rows": [{"symbol": "DEMO-NP1", "quantity": 10, "avg_price": 50}]})
    p = client.get("/api/portfolio").json()
    priced = next(h for h in p["holdings"] if h["symbol"] == "DEMO-NP1")
    t = p["totals_by_currency"]["NPR"]
    assert t["unrealized_pnl"] == priced["unrealized_pnl"] and t["unrealized_pct"] == priced["unrealized_pct"]
    assert client.post("/api/scanner", json={"market": "NP"}).status_code == 200
    for path in ("/api/markets", "/api/instruments?market=NP", "/api/watchlist"):
        assert client.get(path).status_code == 200


@pytest.mark.parametrize("rows", [
    [], [{"symbol": "A B", "quantity": 1, "avg_price": 1}], [{"symbol": "NABIL", "quantity": 0, "avg_price": 1}],
    [{"symbol": "NABIL", "quantity": 1, "avg_price": 0}],
    [{"symbol": "NABIL", "quantity": 1, "avg_price": 1}, {"symbol": "nabil", "quantity": 2, "avg_price": 1}],
])
def test_save_rejects_bad_rows(client, rows):
    assert client.post("/api/portfolio/import", json={"rows": rows}).status_code == 422


def test_import_is_private_and_needs_login(client, anon_client):
    from tests.test_accounts import FIRST, _login
    client.post("/api/admin/users", json={"username": "sita", "password": FIRST})
    sita, _ = _login(client.app, "sita", FIRST)
    assert sita.post("/api/portfolio/import", json={"rows": [{"symbol": "HRL", "quantity": 5, "avg_price": 800}]}).status_code == 200
    assert client.get("/api/portfolio").json()["holdings"] == []
    assert _preview(client, "HRL 5 1").json()["rows"][0]["saved_quantity"] is None
    client.post("/api/auth/logout")
    assert _preview(client, SHARES).status_code == 401
