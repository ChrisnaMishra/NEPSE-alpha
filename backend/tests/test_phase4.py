from datetime import date, timedelta

import pandas as pd
import pytest

from app.services.analytics.reports.daily import to_csv
from app.services.tracking.history import evaluate_record, summarize
from tests.test_api import upload


def bars(rows):
    d0 = date(2025, 1, 1)
    return pd.DataFrame([{"date": d0 + timedelta(days=i), "open": o, "high": h, "low": lo, "close": c}
                         for i, (o, h, lo, c) in enumerate(rows)])


# ---------- outcome evaluation (hand-checked) ----------
def test_evaluate_buy_hand_example():
    # Signal on day 0 (close 10). Entry = day-1 open 10. Day-5 close 11 -> +10%. Target 10.8 hit on day 3 first.
    b = bars([(9, 10, 9, 10), (10, 10.2, 9.9, 10.1), (10.1, 10.5, 10, 10.4), (10.4, 10.9, 10.3, 10.8),
              (10.8, 11, 10.7, 10.9), (10.9, 11.1, 10.8, 11.0)])
    out = evaluate_record({"as_of": "2025-01-01", "stop_loss": 9.5, "target_1": 10.8}, "BUY", b)
    assert out["entry_date"] == "2025-01-02" and out["entry_price"] == 10
    assert out["ret_5"] == pytest.approx(0.1) and out["ret_20"] is None
    assert out["first_hit"] == "target" and out["correct"] is True and out["status"] == "evaluated"


def test_same_bar_stop_and_target_counts_as_stop():
    b = bars([(10, 10, 10, 10), (10, 12, 8, 10)] + [(10, 10, 10, 10)] * 5)
    out = evaluate_record({"as_of": "2025-01-01", "stop_loss": 9, "target_1": 11}, "BUY", b)
    assert out["first_hit"] == "stop"


def test_pending_and_sell_scoring():
    b = bars([(10, 10, 10, 10), (10, 10, 10, 10), (10, 10, 9, 9)])
    assert evaluate_record({"as_of": "2025-01-01"}, "SELL", b)["status"] == "pending"
    b = bars([(10, 10, 10, 10)] + [(10, 10, 9, 9)] * 5)
    out = evaluate_record({"as_of": "2025-01-01"}, "SELL", b)
    assert out["ret_5"] == pytest.approx(-0.1) and out["correct"] is True


def test_summary_hit_rate():
    rows = [{"source": "recorded", "action": "BUY", "status": "evaluated", "ret_5": r, "ret_20": None, "correct": r > 0,
             "first_hit": None, "confidence": 55} for r in (0.02, -0.01, 0.03, 0.01)]
    s = summarize(rows)["recorded"]
    assert s["by_action"]["BUY"]["hit_rate"] == 0.75
    assert s["by_action"]["BUY"]["avg_ret_5"] == pytest.approx(0.0125)
    assert s["by_confidence"]["40-60"]["count"] == 4


# ---------- history API ----------
def test_record_is_idempotent_and_backfill_never_overwrites(client):
    upload(client, market="US", symbol="HIST1", days=200)
    first = client.post("/api/history/record", json={"market": "US"}).json()
    again = client.post("/api/history/record", json={"market": "US"}).json()
    assert first["created"] == 1 and again["updated"] == 1 and again["created"] == 0
    bf = client.post("/api/history/backfill", json={"market": "US", "bars": 30}).json()
    assert bf["kept"] == 1 and bf["created"] == 29
    body = client.get("/api/history/signals?market=US").json()
    assert len(body["rows"]) == 30
    latest = body["rows"][0]
    assert latest["source"] == "recorded" and latest["status"] == "pending"
    assert body["summary"]["backfill"]["by_action"]


def test_backfill_uses_only_past_data(client):
    from app.services.analytics.signals.engine import generate_signal
    from app.services.market_data.simulator import generate
    upload(client, market="US", symbol="HIST2", days=200, drift=0.001)
    client.post("/api/history/backfill", json={"market": "US", "symbols": ["HIST2"], "bars": 40})
    rows = {r["as_of"]: r for r in client.get("/api/history/signals?symbol=HIST2").json()["rows"]}
    full = generate("US", "HIST2", days=200, drift=0.001, vol=0.006, seed=21).bars
    d = sorted(rows)[5]
    part = full[full["date"] <= date.fromisoformat(d)]
    assert rows[d]["action"] == generate_signal(part, "US", "HIST2", today=part["date"].iloc[-1])["action"]


# ---------- alerts ----------
def test_alert_rules_trigger_once_per_bar(client):
    upload(client, market="NP", symbol="ALRT", days=120)
    close = client.get("/api/prices/NP/ALRT").json()["bars"][-1]["close"]
    assert client.post("/api/alerts/rules", json={"market": "NP", "symbol": "ALRT", "kind": "price_above"}).status_code == 422
    assert client.post("/api/alerts/rules", json={"market": "NP", "symbol": "ALRT", "kind": "rsi_above", "threshold": 120}).status_code == 422
    r = client.post("/api/alerts/rules", json={"market": "NP", "symbol": "ALRT", "kind": "price_above", "threshold": close * 0.5})
    assert r.status_code == 201
    rule_id = r.json()["id"]
    client.post("/api/alerts/rules", json={"market": "NP", "symbol": "ALRT", "kind": "price_below", "threshold": close * 0.5})
    ev = client.get("/api/alerts/events").json()
    assert ev["unread"] == 1 and ev["events"][0]["rule_id"] == rule_id and "above" in ev["events"][0]["message"]
    assert client.post("/api/alerts/evaluate").json()["events_created"] == 0  # same bar -> no duplicate
    # A new bar arrives via import -> evaluated automatically, one more event
    res = upload(client, market="NP", symbol="ALRT", days=121, end=date.today() + timedelta(days=3)).json()
    assert res["alerts"]["events_created"] == 1
    client.post("/api/alerts/events/read")
    assert client.get("/api/alerts/events").json()["unread"] == 0
    # Disabled rules are not evaluated
    client.patch(f"/api/alerts/rules/{rule_id}", json={"active": False})
    assert client.post("/api/alerts/evaluate").json()["rules_checked"] == 1
    assert client.delete(f"/api/alerts/rules/{rule_id}").status_code == 204


# ---------- reports & exports ----------
def test_csv_neutralises_formulas():
    text = to_csv([{"a": "=HYPERLINK(1)", "b": -5, "c": "-x", "d": "ok"}])
    assert text.splitlines()[1] == "'=HYPERLINK(1),-5,'-x,ok"


def test_daily_report_and_exports(client):
    upload(client, market="IN", symbol="REP1", days=150)
    upload(client, market="IN", symbol="NIFTY 50".replace(" ", "_"), days=150)
    r = client.get("/api/reports/daily/IN").json()
    assert r["market"] == "IN" and r["latest_bar_date"] and "no live prices" in r["disclaimer"]
    assert sum(r["signal_counts"].values()) == 2
    h = client.get("/api/reports/daily/IN.html")
    assert h.status_code == 200 and "default-src 'none'" in h.headers["content-security-policy"]
    assert "daily report" in h.text and "<script" not in h.text
    client.post("/api/history/record", json={"market": "IN"})
    c = client.get("/api/export/signal-history.csv?market=IN")
    assert c.headers["content-type"].startswith("text/csv") and "attachment" in c.headers["content-disposition"]
    assert c.text.splitlines()[0].startswith("id,market,symbol,as_of,action")
    assert client.get("/api/export/alerts.csv").status_code == 200
    assert client.get("/api/export/holdings.csv").text.startswith("market,symbol")
    assert client.get("/api/export/paper-orders.csv?account_id=999").status_code == 404


def test_phase4_endpoints_require_login(anon_client):
    for path in ("/api/history/signals", "/api/alerts/events", "/api/reports/daily/US", "/api/export/alerts.csv"):
        assert anon_client.get(path).status_code == 401
