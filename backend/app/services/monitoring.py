"""Model registry checks and feature/segment distribution drift monitoring."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.cleaning import Capabilities
from ..models import CustomerPrediction, Dataset
from . import datasets, ml
from .features import build_customer_features
from .utils import jsonable


def _psi(expected: np.ndarray, actual: np.ndarray, bins: np.ndarray) -> float:
    e = np.histogram(expected, bins=bins)[0].astype(float) / max(len(expected), 1)
    a = np.histogram(actual, bins=bins)[0].astype(float) / max(len(actual), 1)
    e = np.clip(e, 1e-6, None)
    a = np.clip(a, 1e-6, None)
    return float(np.sum((a - e) * np.log(a / e)))


def monitoring_report(db: Session, model_id: int | None = None, recent_days: int = 90) -> dict[str, Any]:
    model = ml.get_model(db, model_id)
    bundle = ml.load_bundle(model)
    if model.dataset_id is None:
        raise ml.ModelError("Model has no associated dataset.")
    row = db.get(Dataset, model.dataset_id)
    frame = datasets.load_cleaned(model.dataset_id)
    stored = json.loads(row.capabilities_json)
    caps = Capabilities(**{key: stored.get(key, False) for key in Capabilities.__dataclass_fields__ if key != "derived_revenue"})
    features_all, _ = build_customer_features(frame, caps, reference_date=bundle.get("reference_date"))
    X = features_all[bundle["features"]].astype(float)

    recent = pd.DataFrame(columns=X.columns)
    if caps.dates and "order_date" in frame.columns and "customer" in frame.columns:
        ref = pd.Timestamp(bundle.get("reference_date") or frame["order_date"].max())
        cutoff = ref - pd.Timedelta(days=int(recent_days))
        recent_frame = frame[frame["order_date"] >= cutoff]
        if not recent_frame.empty:
            recent, _ = build_customer_features(recent_frame, caps, reference_date=ref)
            recent = recent[bundle["features"]].astype(float)

    training_quantiles = bundle.get("training_distribution") or {}
    drift: list[dict[str, Any]] = []
    for feature in bundle["features"]:
        if feature not in training_quantiles or feature not in recent.columns or recent.empty:
            continue
        edges = np.asarray(training_quantiles[feature], dtype=float)
        if len(np.unique(edges)) < 3:
            continue
        psi = _psi(X[feature].to_numpy(), recent[feature].to_numpy(), edges)
        if psi < 0.1:
            level = "stable"
        elif psi < 0.2:
            level = "moderate"
        else:
            level = "significant"
        drift.append({
            "feature": feature, "psi": psi, "level": level,
            "training_median": float(np.median(X[feature])),
            "recent_median": float(np.median(recent[feature])),
        })

    training_sizes = {int(key): int(value) for key, value in bundle.get("metrics", {}).get("cluster_sizes", {}).items()}
    training_total = max(1, sum(training_sizes.values()))
    current = db.scalars(
        select(CustomerPrediction).where(CustomerPrediction.model_version_id == model.id)
    ).all()
    current_counts: dict[int, int] = {}
    for row_pred in current:
        current_counts[row_pred.cluster_id] = current_counts.get(row_pred.cluster_id, 0) + 1
    current_total = max(1, sum(current_counts.values()))
    shift = []
    for cluster in sorted(set(training_sizes) | set(current_counts)):
        train_share = training_sizes.get(cluster, 0) / training_total
        now_share = current_counts.get(cluster, 0) / current_total
        shift.append({
            "cluster_id": cluster,
            "training_share": train_share,
            "current_share": now_share,
            "absolute_change": now_share - train_share,
        })

    ood_share = float(np.mean([1 if row.is_ood else 0 for row in current])) if current else 0.0
    warnings: list[str] = []
    for item in drift:
        if item["level"] == "significant":
            warnings.append(f"Significant distribution shift in {item['feature']} (PSI {item['psi']:.2f}).")
    biggest = max(shift, key=lambda row: abs(row["absolute_change"])) if shift else None
    if biggest and abs(biggest["absolute_change"]) > 0.10:
        warnings.append(f"Segment {biggest['cluster_id']} share moved by {biggest['absolute_change']:+.1%} since training.")
    if ood_share > 0.10:
        warnings.append(f"{ood_share:.1%} of assigned customers are flagged as out-of-distribution.")
    if not warnings:
        warnings.append("No significant drift detected against the training distribution.")

    return jsonable({
        "model": ml.model_dict(model),
        "recent_window_days": int(recent_days),
        "recent_customers": int(len(recent)),
        "feature_drift": drift,
        "segment_shift": shift,
        "ood_share": ood_share,
        "warnings": warnings,
        "method": "Population Stability Index (PSI) over decile bins from the training distribution; segment share comparison against training assignments.",
        "note": "Monitoring does not change the model. Activation of a new version always requires user approval.",
    })
