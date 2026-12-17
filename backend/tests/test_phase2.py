from datetime import date, timedelta

import httpx
import pandas as pd
import pytest

from app.core.markets import is_trading_day
from app.services.market_data.alpha_vantage import AlphaVantageProvider
from app.services.market_data.bulk import detect_layout, parse_bulk
from app.services.market_data.simulator import generate
from app.services.market_data.storage import apply_adjustments
from tests.test_api import upload


# ---------- corporate actions ----------
def test_adjustment_hand_example():
    # 2-for-1 split effective 2024-01-03: earlier prices halve, earlier volume doubles.
    df = pd.DataFrame({"date": [date(2024, 1, d) for d in (1, 2, 3, 4)], "open": [100, 100, 50, 50],
                       "high": [100, 100, 50, 50], "low": [100, 100, 50, 50], "close": [100, 100, 50, 50],
                       "volume": [10, 10, 20, 20]})
    out = apply_adjustments(df, [(date(2024, 1, 3), 2.0)])
    assert out["close"].tolist() == [50, 50, 50, 50]
    assert out["volume"].tolist() == [20, 20, 20, 20]
    assert df["close"].tolist() == [100, 100, 50, 50]  # input not mutated


def test_bonus_factor_and_stacking():
    # 10% bonus -> factor 1.1 ; then 2:1 split -> earliest prices divided by 2.2 in total
    df = pd.DataFrame({"date": [date(2024, 1, d) for d in (1, 2, 3)], "open": [110.0] * 3, "high": [110.0] * 3,
                       "low": [110.0] * 3, "close": [220.0, 100.0, 50.0], "volume": [1.0] * 3})
    out = apply_adjustments(df, [(date(2024, 1, 2), 1.1), (date(2024, 1, 3), 2.0)])
    assert out["close"].tolist() == pytest.approx([100.0, 50.0, 50.0])


def _split_csv(symbol_days=200, split_at=150):
    s = generate("US", "SPLT", days=symbol_days, drift=0.0, vol=0.005, seed=4).bars
    s.loc[split_at:, ["open", "high", "low", "close"]] /= 2
    return s, s["date"].iloc[split_at]


def test_corporate_action_api_removes_false_jump(client):
    bars, ex = _split_csv()
    client.post("/api/import/csv", data={"market": "US", "symbol": "SPLT"},
                files={"file": ("s.csv", bars.to_csv(index=False), "text/csv")})
    q = client.get("/api/data-quality/US/SPLT").json()
    assert any(">40%" in w for w in q["warnings"])
    r = client.post("/api/corporate-actions", json={"market": "US", "symbol": "SPLT", "ex_date": str(ex),
                                                    "action_type": "split", "value": 2})
    assert r.status_code == 201 and r.json()["factor"] == 2
    assert client.post("/api/corporate-actions", json={"market": "US", "symbol": "SPLT", "ex_date": str(ex),
                                                       "action_type": "split", "value": 2}).status_code == 409
    q = client.get("/api/data-quality/US/SPLT").json()
    assert not any(">40%" in w for w in q["warnings"])
    assert q["provenance"]["adjusted_for_corporate_actions"] is True
    bonus = client.post("/api/corporate-actions", json={"market": "US", "symbol": "SPLT", "ex_date": "2020-01-01",
                                                        "action_type": "bonus", "value": 10}).json()
    assert bonus["factor"] == pytest.approx(1.1)
    assert len(client.get("/api/corporate-actions/US/SPLT").json()) == 2


# ---------- holidays ----------
def test_holiday_import_affects_calendar(client):
    d = date(2027, 1, 5)  # a Tuesday
    assert is_trading_day("US", d)
    csv = f"date,description\n{d},Test holiday\n2027-01-06,Another\n"
    r = client.post("/api/holidays/US/import", files={"file": ("h.csv", csv, "text/csv")})
    assert r.status_code == 200 and r.json()["inserted"] == 2
    assert not is_trading_day("US", d)
    assert client.post("/api/holidays/US/import", files={"file": ("h.csv", csv, "text/csv")}).json()["inserted"] == 0
    hs = client.get("/api/holidays/US").json()
    assert [h["description"] for h in hs] == ["Test holiday", "Another"]
    us = next(m for m in client.get("/api/markets").json() if m["market"] == "US")
    assert us["holidays_loaded"] is True
    assert client.delete(f"/api/holidays/US/{hs[0]['id']}").status_code == 204
    assert is_trading_day("US", d)


def test_holiday_bad_csv(client):
    r = client.post("/api/holidays/NP/import", files={"file": ("h.csv", "day\nfoo\n", "text/csv")})
    assert r.status_code == 422


# ---------- bulk import ----------
UDIFF = """TradDt,BizDt,Sgmt,Src,FinInstrmTp,FinInstrmId,ISIN,TckrSymb,SctySrs,XpryDt,FininstrmActlXpryDt,StrkPric,OptnTp,FinInstrmNm,OpnPric,HghPric,LwPric,ClsPric,LastPric,PrvsClsgPric,UndrlygPric,SttlmPric,OpnIntrst,ChngInOpnIntrst,TtlTradgVol,TtlTrfVal,TtlNbOfTxsExctd,SsnId,NewBrdLotQty,Rmks
2024-01-01,2024-01-01,CM,NSE,STK,1,X,AAA,EQ,,,,,AAA Ltd,10,11,9,10.5,10.5,10,,,,,1000,1,1,F1,1,
2024-01-01,2024-01-01,CM,NSE,STK,2,Y,BBB,EQ,,,,,BBB Ltd,20,21,19,20.5,20.5,20,,,,,2000,1,1,F1,1,
2024-01-01,2024-01-01,CM,NSE,STK,3,Z,CCC,GS,,,,,Gov bond,99,99,99,99,99,99,,,,,5,1,1,F1,1,
"""


def test_detect_layouts():
    assert detect_layout(["TckrSymb", "SctySrs", "OpnPric", "HghPric", "LwPric", "ClsPric", "TradDt"]) == "nse_udiff"
    assert detect_layout(["SYMBOL", "SERIES", "OPEN", "HIGH", "LOW", "CLOSE", "TIMESTAMP", "TOTTRDQTY"]) == "nse_legacy"
    assert detect_layout(["symbol", "date", "open", "high", "low", "close"]) == "generic"


def test_parse_udiff_keeps_equity_only():
    layout, groups = parse_bulk(UDIFF)
    assert layout == "nse_udiff" and set(groups) == {"AAA", "BBB"}
    assert groups["BBB"]["close"].tolist() == [20.5] and groups["BBB"]["volume"].tolist() == [2000]


def test_bulk_endpoint(client):
    rows = ["symbol,date,open,high,low,close,volume"]
    for sym in ("AAA", "BBB"):
        for d in range(1, 4):
            rows.append(f"{sym},2024-01-0{d},10,11,9,10,100")
    r = client.post("/api/import/bulk", data={"market": "IN"}, files={"file": ("b.csv", "\n".join(rows), "text/csv")})
    body = r.json()
    assert r.status_code == 200 and body.pop("alerts") == {"rules_checked": 0, "events_created": 0}
    assert body == {"layout": "generic", "symbols": 2, "inserted": 6, "updated": 0, "data_status": "imported"}
    assert len(client.get("/api/prices/IN/AAA").json()["bars"]) == 3
    bad = client.post("/api/import/bulk", data={"market": "IN"}, files={"file": ("b.csv", "a,b\n1,2", "text/csv")})
    assert bad.status_code == 422


# ---------- fundamentals ----------
def test_fundamentals_import_feeds_signal(client):
    upload(client, market="US", symbol="FUND")
    csv = "symbol,pe_ratio,pb_ratio,market_cap,sector\nFUND,12,1.5,\"1,000,000\",Tech\nNOPE,10,1,1,X\n"
    r = client.post("/api/import/fundamentals", data={"market": "US", "source": "test file"},
                    files={"file": ("f.csv", csv, "text/csv")})
    assert r.status_code == 200 and r.json()["updated"] == 1 and r.json()["unknown_symbols"] == ["NOPE"]
    sig = client.get("/api/signals/US/FUND").json()
    # P/E 12 -> +0.4 ; P/B 1.5 -> +0.2 ; score 0.6 -> (0.6+1)*50 = 80
    assert sig["scores"]["fundamental"] == 80.0
    snap = client.post("/api/scanner", json={"market": "US", "max_pe": 15}).json()
    assert snap[0]["market_cap"] == 1_000_000 and snap[0]["sector"] == "Tech"


# ---------- relative strength ----------
def test_relative_strength_vs_index(client):
    end = date.today()
    days = [end - timedelta(days=i) for i in range(120)][::-1]
    stock = pd.DataFrame({"date": days, "open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0, "volume": 1})
    index = stock.copy()
    stock.loc[len(stock) - 1, ["open", "high", "low", "close"]] = 121.0   # stock +21% over 60 bars
    index.loc[len(index) - 1, ["open", "high", "low", "close"]] = 110.0   # index +10%
    for sym, df, extra in (("RS1", stock, {}), ("SPX", index, {"is_index": "true", "name": "S&P 500"})):
        client.post("/api/import/csv", data={"market": "US", "symbol": sym, **extra},
                    files={"file": ("x.csv", df.to_csv(index=False), "text/csv")})
    row = client.post("/api/scanner", json={"market": "US"}).json()[0]
    assert row["symbol"] == "RS1"
    assert row["rs_vs_index"] == pytest.approx(1.21 / 1.10 - 1, abs=1e-4)  # = +10%
    assert client.post("/api/scanner", json={"market": "US", "min_rs_index": 0.2}).json() == []


# ---------- Alpha Vantage (mocked HTTP) ----------
def _mock_provider(payload):
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=payload))
    return AlphaVantageProvider(api_key="test", client=httpx.Client(transport=transport))


def test_alpha_vantage_parsing_and_refresh(client):
    from app.database.session import SessionLocal
    from app.services.market_data.refresh import refresh_us
    payload = {"Time Series (Daily)": {
        "2024-01-03": {"1. open": "11", "2. high": "12", "3. low": "10", "4. close": "11.5", "5. volume": "500"},
        "2024-01-02": {"1. open": "10", "2. high": "11", "3. low": "9", "4. close": "10.5", "5. volume": "400"}}}
    s = _mock_provider(payload).fetch_history("US", "ibm")
    assert s.data_status == "historical" and s.bars["close"].tolist() == [10.5, 11.5]
    db = SessionLocal()
    try:
        res = refresh_us(db, ["IBM"], provider=_mock_provider(payload))
    finally:
        db.close()
    assert res["refreshed"] == [{"symbol": "IBM", "inserted": 2, "updated": 0}]
    assert client.get("/api/prices/US/IBM").json()["provenance"]["data_status"] == "historical"


def test_alpha_vantage_quota_message_stops_run():
    from app.database.session import SessionLocal
    from app.services.market_data.refresh import refresh_us
    db = SessionLocal()
    try:
        res = refresh_us(db, ["A", "B"], provider=_mock_provider({"Information": "API rate limit is 25 requests per day."}))
    finally:
        db.close()
    assert len(res["failed"]) == 1 and res["refreshed"] == []


def test_refresh_endpoint_without_key(client):
    r = client.post("/api/providers/alpha-vantage/refresh", json={"symbols": ["IBM"]})
    assert r.status_code == 400 and "ALPHA_VANTAGE_API_KEY" in r.json()["detail"]
