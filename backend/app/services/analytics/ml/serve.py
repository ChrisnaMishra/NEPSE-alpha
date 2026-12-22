"""Serving: load the active approved model for a market and score the latest bar.
Artifacts are verified against the SHA-256 recorded at training time before loading."""
from __future__ import annotations

import hashlib

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MLModel
from app.services.analytics.ml.features import FEATURES, build_features
from app.services.analytics.ml.train import artifact_file

_cache: dict[int, object] = {}


def active_model(db: Session, market: str, horizon: int = 5) -> MLModel | None:
    return db.scalar(select(MLModel).where(MLModel.market == market, MLModel.horizon == horizon,
                                           MLModel.status == "approved").order_by(MLModel.id.desc()).limit(1))


def _load(rec: MLModel):
    if rec.id in _cache:
        return _cache[rec.id]
    path = artifact_file(rec)
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != rec.artifact_sha256:
        raise RuntimeError(f"Model artifact {path.name} failed integrity check")
    model = joblib.load(path)
    _cache[rec.id] = model
    return model


def predict_latest(db: Session, market: str, df: pd.DataFrame) -> dict | None:
    rec = active_model(db, market)
    if rec is None or len(df) < 80:
        return None
    f = build_features(df).replace([np.inf, -np.inf], np.nan)
    last = f[FEATURES].iloc[[-1]]
    if last.isna().any(axis=None):
        return {"status": "insufficient_features", "model_id": rec.id}
    try:
        p = float(_load(rec).predict_proba(last.to_numpy(float))[0, 1])
    except (OSError, RuntimeError) as exc:
        return {"status": "error", "model_id": rec.id, "error": str(exc)}
    oos = rec.report["candidates"][rec.model_type]["oos"]
    return {"status": "approved", "model_id": rec.id, "model_type": rec.model_type, "horizon": rec.horizon,
            "p_up": round(p, 4), "oos_auc": oos["auc"], "oos_brier": oos["brier"],
            "trained_on": rec.report.get("data_range"),
            "note": f"Estimated probability that price is higher in {rec.horizon} bars, before costs. Not a profit guarantee."}
