from datetime import date, timedelta

from app.services.market_data.simulator import generate


def upload(client, market="NP", symbol="DEMO-NP1", days=300, end=None, drift=0.003, **extra):
    s = generate(market, symbol, days=days, drift=drift, vol=0.006, seed=21, end=end).bars
    csv = s.to_csv(index=False)
    return client.post("/api/import/csv", data={"market": market, "symbol": symbol, "name": "Demo Co", **extra},
                       files={"file": ("demo.csv", csv, "text/csv")})


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["real_trading_enabled"] is False
    r = client.get("/api/health/ready")
    assert r.status_code == 200 and r.json()["database"] == "ok"


def test_import_and_reimport_no_duplicates(client):
    r = upload(client)
    assert r.status_code == 200, r.text
    assert r.json()["inserted"] == 300 and r.json()["data_status"] == "imported"
    r = upload(client)
    assert r.json()["inserted"] == 0 and r.json()["updated"] == 300
    p = client.get("/api/prices/NP/DEMO-NP1").json()
    assert len(p["bars"]) == 300 and p["provenance"]["data_status"] == "imported"


def test_import_rejects_bad_csv_and_symbol(client):
    r = client.post("/api/import/csv", data={"market": "NP", "symbol": "X"},
                    files={"file": ("x.csv", "foo,bar\n1,2\n", "text/csv")})
    assert r.status_code == 422
    r = client.post("/api/import/csv", data={"market": "NP", "symbol": "bad symbol;drop"},
                    files={"file": ("x.csv", "date,open,high,low,close\n", "text/csv")})
    assert r.status_code == 422


def test_markets_show_no_index_data_rather_than_fake(client):
    m = client.get("/api/markets").json()
    np_ = next(x for x in m if x["market"] == "NP")
    assert np_["indices"][0]["status"] == "no_data"


def test_signal_scanner_analysts(client):
    upload(client)
    sig = client.get("/api/signals/NP/DEMO-NP1").json()
    assert sig["action"] in {"BUY", "SELL", "HOLD"}
    assert sig["provenance"]["data_status"] == "imported"
    rows = client.post("/api/scanner", json={"market": "NP", "min_rsi": 0, "max_rsi": 100}).json()
    assert rows and rows[0]["symbol"] == "DEMO-NP1"
    assert client.post("/api/scanner", json={"market": "NP", "min_price": 1e9}).json() == []
    team = client.get("/api/analysts/NP/DEMO-NP1").json()
    assert len(team["agents"]) == 6 and team["final"]["recommendation"] in {"BUY", "SELL", "HOLD", "NO TRADE"}
    assert client.get("/api/signals/NP/NOPE").status_code == 404


def test_backtest_endpoint(client):
    upload(client)
    r = client.post("/api/backtest", json={"market": "NP", "symbol": "DEMO-NP1", "strategy": "sma_crossover",
                                           "initial_capital": 1_000_000})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["assumptions"]["fee_model"] == "NepseFeeModel" and body["assumptions"]["lot_size"] == 10
    assert len(body["equity_curve"]) == 300


def test_backtest_rejects_stale_market_data(client):
    upload(client, symbol="STALE-BT", end=date.today() - timedelta(days=40))
    r = client.post("/api/backtest", json={"market": "NP", "symbol": "STALE-BT", "strategy": "sma_crossover"})
    assert r.status_code == 422
    assert "market data is stale" in r.json()["detail"]


def test_backtest_rejects_invalid_date_range(client):
    upload(client, symbol="BAD-RANGE")
    r = client.post("/api/backtest", json={"market": "NP", "symbol": "BAD-RANGE", "strategy": "sma_crossover",
                                           "start": "2026-12-20", "end": "2026-12-01"})
    assert r.status_code == 422
    assert "start date must be on or before end date" in r.json()["detail"]


def test_portfolio_backtest_rejects_stale_selected_symbol(client):
    upload(client, symbol="STALE-PORT", end=date.today() - timedelta(days=40))
    r = client.post("/api/backtest/portfolio", json={"market": "NP", "symbols": ["STALE-PORT"],
                                                      "strategy": "sma_crossover"})
    assert r.status_code == 422
    assert "STALE-PORT" in r.json()["detail"] and "stale data" in r.json()["detail"]


def test_portfolio_backtest_of_all_stocks_leaves_out_and_reports_stale_ones(client):
    upload(client, symbol="GOOD-PORT")
    upload(client, symbol="STALE-PORT", end=date.today() - timedelta(days=40))
    r = client.post("/api/backtest/portfolio", json={"market": "NP", "strategy": "sma_crossover"})
    assert r.status_code == 200, r.text
    assert r.json()["symbols"] == ["GOOD-PORT"]
    assert len(r.json()["skipped"]) == 1 and r.json()["skipped"][0].startswith("STALE-PORT: stale data")


def test_portfolio_backtest_rejects_invalid_date_range(client):
    upload(client, symbol="RANGE-PORT")
    r = client.post("/api/backtest/portfolio", json={"market": "NP", "symbols": ["RANGE-PORT"],
                                                      "strategy": "sma_crossover",
                                                      "start": "2026-12-20", "end": "2026-12-01"})
    assert r.status_code == 422
    assert "start date must be on or before end date" in r.json()["detail"]


def test_paper_trading_flow(client):
    upload(client)
    acct = client.post("/api/paper/accounts", json={"name": "t", "market": "NP", "initial_cash": 100000}).json()
    aid = acct["id"]
    assert client.post(f"/api/paper/accounts/{aid}/orders", json={"symbol": "DEMO-NP1", "side": "BUY", "quantity": 5}).status_code == 422  # lot 10
    r = client.post(f"/api/paper/accounts/{aid}/orders", json={"symbol": "DEMO-NP1", "side": "BUY", "quantity": 10})
    assert r.status_code == 201, r.text
    buy = r.json()
    assert buy["fill_type"] == "SIMULATED_FILL" and buy["fees"] > 0
    summary = client.get(f"/api/paper/accounts/{aid}").json()
    expected_cash = 100000 - 10 * buy["fill_price"] - buy["fees"]
    assert abs(summary["cash"] - expected_cash) < 0.01
    assert summary["positions"][0]["quantity"] == 10
    assert client.post(f"/api/paper/accounts/{aid}/orders", json={"symbol": "DEMO-NP1", "side": "SELL", "quantity": 20}).status_code == 422
    sell = client.post(f"/api/paper/accounts/{aid}/orders", json={"symbol": "DEMO-NP1", "side": "SELL", "quantity": 10}).json()
    # same price both sides -> realised P/L = -(buy fees + sell fees)
    assert abs(sell["realized_pnl"] + buy["fees"] + sell["fees"]) < 0.01
    assert len(client.get(f"/api/paper/accounts/{aid}/orders").json()) == 2


def test_paper_rejects_stale_price(client):
    upload(client, symbol="OLD", end=date.today() - timedelta(days=40))
    aid = client.post("/api/paper/accounts", json={"name": "t", "market": "NP"}).json()["id"]
    r = client.post(f"/api/paper/accounts/{aid}/orders", json={"symbol": "OLD", "side": "BUY", "quantity": 10})
    assert r.status_code == 422 and "days old" in r.json()["detail"]


def test_paper_rejects_future_dated_price(client):
    upload(client, symbol="FUTURE", end=date.today() + timedelta(days=10))
    aid = client.post("/api/paper/accounts", json={"name": "future test", "market": "NP"}).json()["id"]
    r = client.post(f"/api/paper/accounts/{aid}/orders", json={"symbol": "FUTURE", "side": "BUY", "quantity": 10})
    assert r.status_code == 422 and "future-dated" in r.json()["detail"]


def test_portfolio_and_watchlist(client):
    upload(client)
    assert client.post("/api/portfolio/holdings", json={"market": "NP", "symbol": "DEMO-NP1", "quantity": 100,
                                                        "avg_price": 50}).status_code == 201
    p = client.get("/api/portfolio").json()
    h = p["holdings"][0]
    assert h["unrealized_pnl"] == round(100 * h["last_price"] - 5000, 2)
    assert p["risk"]["annualized_volatility"] > 0
    assert client.post("/api/portfolio/holdings", json={"market": "NP", "symbol": "DEMO-NP1", "quantity": -1,
                                                        "avg_price": 50}).status_code == 422
    assert client.post("/api/watchlist", json={"market": "NP", "symbol": "DEMO-NP1"}).status_code == 201
    assert client.post("/api/watchlist", json={"market": "NP", "symbol": "DEMO-NP1"}).status_code == 409
    assert client.get("/api/watchlist").json()[0]["snapshot"]["symbol"] == "DEMO-NP1"


def test_assistant_uses_stored_data_only(client):
    r = client.post("/api/assistant/ask", json={"question": "which stocks show strong momentum?"}).json()
    assert "No stored price data" in r["answer"] and r["llm_used"] is False
    upload(client)
    r = client.post("/api/assistant/ask", json={"question": "why DEMO-NP1"}).json()
    assert r["sources"][0]["data_status"] == "imported"
