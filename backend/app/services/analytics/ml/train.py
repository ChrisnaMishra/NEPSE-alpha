"""Walk-forward training, evaluation against baselines, and the promotion gate.

Target: probability that close[t+horizon] > close[t] (before costs).
A model is APPROVED for use in signals only if, out of sample, it beats both the rule engine
and a constant base-rate forecast by the margins below, and was trained on non-simulated data.
"""
from __future__ import annotations

import hashlib
import importlib.util
import inspect
import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR
from app.models import Instrument, MLModel
from app.services.analytics.ml.features import FEATURES, dataset
from app.services.analytics.ml.walkforward import walk_forward_splits
from app.services.analytics.signals import engine
from app.services.market_data.storage import load_bars

MODEL_DIR = Path(os.getenv("MODEL_DIR") or BACKEND_DIR / "model_store")
MIN_OOS_SAMPLES = 300
MIN_AUC = 0.53
MIN_AUC_EDGE_OVER_RULES = 0.02


def _logistic() -> LogisticRegression:
    # scikit-learn >= 1.10 uses alpha (= 1/C); older versions only accept C. Same model either way.
    if "alpha" in inspect.signature(LogisticRegression).parameters:
        return LogisticRegression(alpha=2.0, max_iter=2000)
    return LogisticRegression(C=0.5, max_iter=2000)


def candidates() -> dict:
    c = {
        "logistic": lambda: make_pipeline(StandardScaler(), _logistic()),
        "gradient_boosting": lambda: HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=150,
                                                                   l2_regularization=1.0, random_state=0),
    }
    if importlib.util.find_spec("xgboost"):
        from xgboost import XGBClassifier
        c["xgboost"] = lambda: XGBClassifier(n_estimators=150, max_depth=3, learning_rate=0.05, subsample=0.8,
                                             random_state=0, verbosity=0)
    return c


def rule_probability(data: pd.DataFrame) -> np.ndarray:
    """Map the rule engine's composite score (-1..1) to a pseudo-probability for comparison."""
    out = np.empty(len(data))
    for i, row in enumerate(data.itertuples(index=False)):
        r = pd.Series(row._asdict())
        t, _ = engine.score_trend(r)
        k, _ = engine.score_technical(r)
        v, _ = engine.score_volume(r, r["close"] / (1 + r["ret_1"]))
        comp = (0.4 * t + 0.35 * k + 0.1 * v) / 0.85
        out[i] = 0.5 + comp / 2
    return np.clip(out, 0.01, 0.99)


def _metrics(y: np.ndarray, p: np.ndarray) -> dict:
    two_classes = len(np.unique(y)) == 2
    return {"n": int(len(y)), "auc": round(float(roc_auc_score(y, p)), 4) if two_classes else None,
            "brier": round(float(brier_score_loss(y, p)), 5),
            "log_loss": round(float(log_loss(y, np.clip(p, 1e-6, 1 - 1e-6), labels=[0, 1])), 5),
            "accuracy": round(float(accuracy_score(y, p >= 0.5)), 4)}


def calibration_bins(y: np.ndarray, p: np.ndarray, bins: int = 10) -> list[dict]:
    edges = np.linspace(0, 1, bins + 1)
    out = []
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        m = (p >= lo) & (p < hi) if hi < 1 else (p >= lo) & (p <= hi)
        if m.sum():
            out.append({"bin": f"{lo:.1f}-{hi:.1f}", "count": int(m.sum()), "mean_predicted": round(float(p[m].mean()), 4),
                        "observed_up_rate": round(float(y[m].mean()), 4)})
    return out


def evaluate(data: pd.DataFrame, horizon: int, n_folds: int = 5, min_train_dates: int = 120) -> dict:
    labelled = data.dropna(subset=["label"]).reset_index(drop=True)
    folds = walk_forward_splits(labelled["date"], horizon, n_folds, min_train_dates)
    X, y = labelled[FEATURES].to_numpy(float), labelled["label"].to_numpy(int)
    oos_idx = np.concatenate([f.test_idx for f in folds])
    rules_p = rule_probability(labelled.iloc[oos_idx])
    base_p = np.concatenate([np.full(len(f.test_idx), y[f.train_idx].mean()) for f in folds])
    y_oos = y[oos_idx]
    results = {}
    for name, make in candidates().items():
        preds, fold_rows = [], []
        for f in folds:
            if len(np.unique(y[f.train_idx])) < 2:
                raise ValueError("A training fold has only one class; need more varied history")
            m = make().fit(X[f.train_idx], y[f.train_idx])
            p = m.predict_proba(X[f.test_idx])[:, 1]
            preds.append(p)
            fold_rows.append({"train_end": str(f.train_end), "test_start": str(f.test_start), "test_end": str(f.test_end),
                              "n_train": int(len(f.train_idx)), **_metrics(y[f.test_idx], p)})
        p_all = np.concatenate(preds)
        hi = p_all >= 0.55
        fwd = labelled["fwd_ret"].to_numpy(float)[oos_idx]
        results[name] = {"oos": _metrics(y_oos, p_all), "folds": fold_rows, "calibration": calibration_bins(y_oos, p_all),
                         "economic_before_costs": {
                             "mean_fwd_return_all": round(float(fwd.mean()), 5),
                             "mean_fwd_return_when_p_ge_0.55": round(float(fwd[hi].mean()), 5) if hi.any() else None,
                             "share_of_rows_p_ge_0.55": round(float(hi.mean()), 4)}}
    return {"rows_labelled": int(len(labelled)), "folds": len(folds), "candidates": results,
            "baselines": {"rule_engine": _metrics(y_oos, rules_p), "base_rate": _metrics(y_oos, base_p)}}


def gate(best: dict, baselines: dict, data_statuses: set[str]) -> list[str]:
    """Return reasons for rejection (empty list = approved)."""
    reasons = []
    oos = best["oos"]
    if oos["n"] < MIN_OOS_SAMPLES:
        reasons.append(f"Only {oos['n']} out-of-sample rows (need {MIN_OOS_SAMPLES})")
    if oos["auc"] is None or oos["auc"] < MIN_AUC:
        reasons.append(f"Out-of-sample AUC {oos['auc']} below {MIN_AUC}")
    rule_auc = baselines["rule_engine"]["auc"] or 0.5
    if oos["auc"] is not None and oos["auc"] < rule_auc + MIN_AUC_EDGE_OVER_RULES:
        reasons.append(f"AUC {oos['auc']} does not beat rule engine ({rule_auc}) by {MIN_AUC_EDGE_OVER_RULES}")
    if oos["brier"] >= baselines["base_rate"]["brier"]:
        reasons.append(f"Brier {oos['brier']} not better than base-rate forecast ({baselines['base_rate']['brier']})")
    if "simulated" in data_statuses:
        reasons.append("Trained on simulated data: never approved for live signals")
    return reasons


def load_market_frames(db: Session, market: str, symbols: list[str] | None = None) -> tuple[dict, set[str]]:
    q = select(Instrument).where(Instrument.market == market, Instrument.is_index == 0)
    frames, statuses = {}, set()
    for inst in db.scalars(q):
        if symbols and inst.symbol not in symbols:
            continue
        df = load_bars(db, inst)
        if len(df) >= 80:
            frames[inst.symbol] = df
            statuses |= set(df["data_status"])
    return frames, statuses


def train_market(db: Session, market: str, horizon: int = 5, model_type: str = "auto",
                 symbols: list[str] | None = None, n_folds: int = 5, min_train_dates: int = 120) -> MLModel:
    frames, statuses = load_market_frames(db, market, symbols)
    if not frames:
        raise ValueError("No instruments with at least 80 bars in this market")
    data = dataset(frames, horizon)
    report = evaluate(data, horizon, n_folds, min_train_dates)
    cands = report["candidates"]
    if model_type != "auto":
        if model_type not in cands:
            raise ValueError(f"Unknown model_type {model_type}; available: {sorted(cands)}")
        chosen = model_type
    else:
        chosen = max(cands, key=lambda k: (cands[k]["oos"]["auc"] or 0))
    reasons = gate(cands[chosen], report["baselines"], statuses)
    report.update({"chosen": chosen, "gate": {"approved": not reasons, "reasons": reasons,
                   "rules": {"min_oos_samples": MIN_OOS_SAMPLES, "min_auc": MIN_AUC,
                             "min_auc_edge_over_rules": MIN_AUC_EDGE_OVER_RULES}},
                   "symbols": sorted(frames), "data_statuses": sorted(statuses), "horizon": horizon,
                   "target": f"P(close[t+{horizon}] > close[t]), before costs",
                   "data_range": {"start": str(data["date"].min()), "end": str(data["date"].max())}})
    rec = MLModel(market=market, horizon=horizon, model_type=chosen, features=FEATURES,
                  status="approved" if not reasons else "rejected", report=report)
    db.add(rec)
    db.flush()
    if not reasons:
        labelled = data.dropna(subset=["label"])
        final = candidates()[chosen]().fit(labelled[FEATURES].to_numpy(float), labelled["label"].to_numpy(int))
        MODEL_DIR.mkdir(exist_ok=True)
        path = MODEL_DIR / f"ml_{rec.id}.joblib"
        joblib.dump(final, path)
        rec.artifact_path = path.name
        rec.artifact_sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        # Only one approved model per market+horizon is active; older ones are retired.
        for old in db.scalars(select(MLModel).where(MLModel.market == market, MLModel.horizon == horizon,
                                                    MLModel.status == "approved", MLModel.id != rec.id)):
            old.status = "retired"
    db.commit()
    return rec


def artifact_file(rec: MLModel) -> Path:
    return MODEL_DIR / Path(rec.artifact_path).name  # name only: never follow stored paths elsewhere
