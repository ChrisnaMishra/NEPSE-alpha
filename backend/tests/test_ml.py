from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from app.services.analytics.ml import serve
from app.services.analytics.ml.features import FEATURES, add_label, build_features
from app.services.analytics.ml.train import gate
from app.services.analytics.ml.walkforward import walk_forward_splits


def bars_from_returns(rets: np.ndarray, volume: np.ndarray, end: date | None = None) -> pd.DataFrame:
    end = end or date.today()
    days, d = [], end
    while len(days) < len(rets):
        if d.weekday() < 5:
            days.append(d)
        d -= timedelta(days=1)
    close = 100 * np.exp(np.cumsum(rets))
    open_ = np.concatenate([[100], close[:-1]])
    return pd.DataFrame({"date": days[::-1], "open": open_, "high": np.maximum(open_, close) * 1.002,
                         "low": np.minimum(open_, close) * 0.998, "close": close, "volume": volume})


def planted(seed: int, n: int = 520) -> pd.DataFrame:
    """Future 5-day drift depends on whether today's volume is above normal (rules ignore this)."""
    rng = np.random.default_rng(seed)
    vol = rng.lognormal(10, 0.6, n)
    spike = np.where(vol > np.median(vol), 1.0, -1.0)
    drift = np.zeros(n)
    for k in range(1, 6):
        drift[k:] += 0.0025 * spike[:-k]
    return bars_from_returns(drift + rng.normal(0, 0.008, n), vol)


def random_walk(seed: int, n: int = 520) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    return bars_from_returns(rng.normal(0, 0.012, n), rng.lognormal(10, 0.5, n))


def up(client, market, sym, df):
    r = client.post("/api/import/csv", data={"market": market, "symbol": sym},
                    files={"file": ("x.csv", df.to_csv(index=False), "text/csv")})
    assert r.status_code == 200, r.text


# ---------- features & labels ----------
def test_label_hand_example():
    f = add_label(pd.DataFrame({"close": [1.0, 2.0, 3.0, 2.0]}), 1)
    assert f["label"].tolist()[:3] == [1.0, 1.0, 0.0] and np.isnan(f["label"].iloc[3])


def test_features_are_causal():
    df = random_walk(1, 300)
    a = build_features(df)
    df2 = df.copy()
    df2.loc[250:, ["open", "high", "low", "close", "volume"]] *= 5
    b = build_features(df2)
    pd.testing.assert_frame_equal(a.loc[:249, FEATURES], b.loc[:249, FEATURES])


# ---------- walk-forward ----------
def test_walk_forward_purge_and_order():
    dates = pd.Series(np.repeat(pd.date_range("2024-01-01", periods=300).date, 3))
    folds = walk_forward_splits(dates, horizon=5, n_folds=4, min_train_dates=100)
    uniq = sorted(set(dates))
    assert len(folds) == 4
    prev_test_end = None
    for f in folds:
        train_d, test_d = set(dates.iloc[f.train_idx]), set(dates.iloc[f.test_idx])
        assert not train_d & test_d
        assert max(train_d) < min(test_d)
        gap = uniq.index(min(test_d)) - uniq.index(max(train_d)) - 1
        assert gap >= 5  # purge covers the label horizon
        if prev_test_end:
            assert min(test_d) > prev_test_end
        prev_test_end = max(test_d)


def test_walk_forward_rejects_short_history():
    with pytest.raises(ValueError):
        walk_forward_splits(pd.Series(pd.date_range("2024-01-01", periods=50).date), 5)


# ---------- gate ----------
def test_gate_never_approves_simulated_data():
    good = {"oos": {"n": 1000, "auc": 0.7, "brier": 0.2}}
    base = {"rule_engine": {"auc": 0.5}, "base_rate": {"brier": 0.25}}
    assert gate(good, base, {"imported"}) == []
    assert any("simulated" in r for r in gate(good, base, {"imported", "simulated"}))


# ---------- end to end ----------
def test_random_walk_is_rejected(client):
    for i in range(6):
        up(client, "US", f"RW{i}", random_walk(100 + i))
    r = client.post("/api/ml/train", json={"market": "US"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "rejected" and body["gate_reasons"]
    assert body["report"]["baselines"]["rule_engine"]["n"] == body["oos_n"]
    # No approved model -> signals keep the heuristic confidence
    sig = client.get("/api/signals/US/RW0").json()
    assert sig["ml_model"]["status"] == "none"


def test_planted_signal_is_learned_and_served(client):
    for i in range(8):
        up(client, "US", f"PL{i}", planted(200 + i))
    body = client.post("/api/ml/train", json={"market": "US"}).json()
    rep = body["report"]
    assert body["status"] == "approved", body["gate_reasons"]
    assert body["oos_auc"] >= rep["baselines"]["rule_engine"]["auc"] + 0.02
    assert rep["candidates"][body["model_type"]]["calibration"]
    sig = client.get("/api/signals/US/PL0").json()
    assert sig["ml_model"]["status"] == "approved" and 0 <= sig["ml_model"]["p_up"] <= 1
    if sig["action"] in ("BUY", "SELL"):
        assert sig["confidence_source"] == "ml_calibrated_probability"
    team = client.get("/api/analysts/US/PL0").json()
    assert team["ml_used"] is True

    # Tampered artifact is refused and the signal falls back to the heuristic.
    from app.database.session import SessionLocal
    from app.models import MLModel
    from app.services.analytics.ml.train import artifact_file
    db = SessionLocal()
    path = artifact_file(db.get(MLModel, body["id"]))
    db.close()
    path.write_bytes(path.read_bytes() + b"x")
    serve._cache.clear()
    sig = client.get("/api/signals/US/PL0").json()
    assert sig["ml_model"]["status"] == "error" and sig["confidence_source"] == "factor_agreement"

    # Retiring the model stops it being served; a newer approval retires older ones.
    assert client.post(f"/api/ml/models/{body['id']}/retire").json()["status"] == "retired"
    assert client.get("/api/signals/US/PL0").json()["ml_model"]["status"] == "none"
    listed = client.get("/api/ml/models?market=US").json()
    assert listed[0]["id"] == body["id"] and listed[0]["status"] == "retired"


def test_train_needs_data(client):
    assert client.post("/api/ml/train", json={"market": "NP"}).status_code == 422
