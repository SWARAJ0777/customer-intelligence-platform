"""Individual and bulk assignment of new customers to existing segments.

The model is loaded once and never retrained per request. Distances are
reported as distances and quality bands, never as calibrated probabilities.
"""

from __future__ import annotations

import io
import json
import uuid
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Dataset
from . import datasets, ml
from .preprocessing import ood_flags
from .system import get_setting
from .utils import dataframe_records, jsonable, pseudonymise_frame, safe_float


def _predict_frame(frame: pd.DataFrame, bundle: dict[str, Any]) -> dict[str, Any]:
    features = bundle["features"]
    missing = [name for name in features if name not in frame.columns]
    if missing:
        raise ValueError(f"Missing required feature columns: {', '.join(missing)}")
    X = frame[features].apply(pd.to_numeric, errors="coerce")
    # Reduce explicitly to one boolean per row. Combining a pandas Series with
    # a 2-D NumPy array here misaligns when the frame has a single row.
    values = X.to_numpy(dtype=float)
    bad_rows = ~np.isfinite(values).all(axis=1)
    if bad_rows.any():
        raise ValueError("One or more feature values are missing or not finite numbers.")

    scaled = bundle["preprocessor"].transform(X)
    estimator = bundle["estimator"]
    labels = np.asarray(estimator.predict(scaled) if hasattr(estimator, "predict") else estimator.fit_predict(scaled))
    centroids = np.asarray(bundle["centroids"])
    distances = np.linalg.norm(scaled - centroids[labels], axis=1)
    all_distances = np.linalg.norm(scaled[:, None, :] - centroids[None, :, :], axis=2)
    runner_up = np.sort(all_distances, axis=1)[:, 1] if all_distances.shape[1] > 1 else np.full(len(frame), np.inf)
    margin = (runner_up - distances) / np.maximum(distances, 1e-9)
    outlier, reasons = ood_flags(X, features, bundle["preprocessor"], bundle["ood"]["bounds"], bundle["ood"])

    results: list[dict[str, Any]] = []
    for index in range(len(frame)):
        cluster = int(labels[index])
        percentiles = bundle.get("distance_percentiles", {}).get(str(cluster), [0, 1, 2, 3])
        distance_percentile = float(np.searchsorted(percentiles, distances[index], side="right") / 4)
        severe = bool(outlier[index]) and (distance_percentile >= 0.95 or len(reasons[index].split(";")) >= 3)
        if distance_percentile < 0.9 and margin[index] > 0.15 and not outlier[index]:
            quality = "high"
        elif distance_percentile < 0.99 and not severe:
            quality = "medium"
        else:
            quality = "low"
        results.append({
            "cluster_id": cluster,
            "distance": round(float(distances[index]), 4),
            "assignment_margin": round(float(margin[index]), 4),
            "distance_percentile_band": distance_percentile,
            "quality": quality,
            "is_ood": bool(outlier[index]),
            "ood_reasons": reasons[index],
            "should_abstain": severe,
        })
    return {"rows": results, "X": X, "features": features, "labels": labels}


def _recommendations(label: str, comparison: dict[str, float]) -> list[str]:
    advice: list[str] = []
    if "Champions" in label:
        advice.append("Recognise this customer with early access or a loyalty reward; protect the relationship.")
    if "At-Risk" in label:
        advice.append("Trigger a re-engagement campaign; the profile resembles previously frequent but inactive customers.")
    if "High-Value" in label:
        advice.append("Assign a dedicated account contact and cross-sell complementary categories.")
    if "Price-Sensitive" in label:
        advice.append("Use targeted, time-limited offers rather than blanket discounts to protect margin.")
    if "New" in label or "Potential Loyalist" in label:
        advice.append("Encourage a second purchase with onboarding guidance and a relevant product bundle.")
    if "Low-Engagement" in label:
        advice.append("Keep acquisition spend low and test a low-cost reactivation message before deeper investment.")
    if comparison.get("aov", 0) < -0.2:
        advice.append("Average order value is materially below this segment's median; test bundling or tiered shipping thresholds.")
    if comparison.get("frequency", 0) < -0.2:
        advice.append("Purchase frequency trails the segment median; a repeat-purchase reminder may help.")
    return advice[:5] or ["Maintain the current treatment and monitor the next purchase for movement between segments."]


def classify_customer(db: Session, values: dict[str, Any], model_id: int | None = None) -> dict[str, Any]:
    model = ml.get_model(db, model_id)
    bundle = ml.load_bundle(model)
    features = bundle["features"]
    parsed: dict[str, float] = {}
    for name in features:
        number = safe_float(values.get(name))
        if number is None:
            raise ValueError(f"'{name}' must be a finite number.")
        if number < 0:
            raise ValueError(f"'{name}' cannot be negative.")
        parsed[name] = number
    prediction = _predict_frame(pd.DataFrame([parsed]), bundle)["rows"][0]
    profile_result = ml.model_profiles(db, model.id)
    profile = next((p for p in profile_result["profiles"] if p["cluster_id"] == prediction["cluster_id"]), None)
    if profile is None:
        raise RuntimeError("Segment profile is unavailable for the assigned cluster.")

    comparison: dict[str, float] = {}
    for name in features:
        median = profile["medians"].get(name, 0.0)
        comparison[name] = 0.0 if not median else round((parsed[name] - median) / abs(median), 4)
    advice = _recommendations(str(profile["label"]), comparison)
    return {
        "model_version": model.version,
        "prediction": prediction,
        "segment": profile,
        "feature_values": parsed,
        "comparison_to_segment_median": comparison,
        "recommendations": advice,
        "caveats": [
            "Cluster assignment is not a supervised prediction and carries no calibrated probability.",
            "Distance and margin describe geometry in the fitted feature space only.",
            "Recommendations are rule-based hypotheses, not causal estimates.",
        ],
    }


def bulk_assign(db: Session, file_bytes: bytes, filename: str, model_id: int | None = None) -> dict[str, Any]:
    """Assign a batch of customers from an uploaded CSV/XLSX feature table."""
    model = ml.get_model(db, model_id)
    bundle = ml.load_bundle(model)
    features = bundle["features"]
    extension = Path(filename).suffix.lower()
    try:
        if extension in {".xlsx", ".xls"}:
            raw = pd.read_excel(io.BytesIO(file_bytes))
        else:
            raw = pd.read_csv(io.BytesIO(file_bytes))
    except Exception as exc:
        raise ValueError(f"The batch file could not be read: {exc}") from exc
    if raw.empty:
        raise ValueError("The batch file contains no rows.")
    raw.columns = [str(column).strip() for column in raw.columns]

    missing = [name for name in features if name not in raw.columns]
    invalid_rows: list[dict[str, Any]] = []
    if missing:
        return {
            "status": "invalid",
            "message": f"Missing required columns: {', '.join(missing)}",
            "required_columns": features,
            "found_columns": list(raw.columns),
            "assigned": [],
            "invalid": [],
        }

    numeric = raw[features].apply(pd.to_numeric, errors="coerce")
    numeric_values = numeric.to_numpy(dtype=float)
    bad_mask = ~np.isfinite(numeric_values).all(axis=1) | (numeric_values < 0).any(axis=1)
    for index, row in raw.loc[bad_mask].head(200).iterrows():
        invalid_rows.append({"row": int(index) + 2, "reason": "missing/negative/non-numeric required feature", "record": jsonable(row.to_dict())})
    good = raw.loc[~bad_mask].copy()
    if good.empty:
        return {
            "status": "invalid", "message": "No valid customer rows were found.",
            "required_columns": features, "assigned": [], "invalid": invalid_rows,
        }

    prediction = _predict_frame(good, bundle)
    profile_result = ml.model_profiles(db, model.id)
    labels = {profile["cluster_id"]: profile for profile in profile_result["profiles"]}
    assigned = []
    for index, (_, row) in enumerate(good.iterrows()):
        result = prediction["rows"][index]
        profile = labels.get(result["cluster_id"], {})
        record = jsonable(row.to_dict())
        record.update({
            "segment": profile.get("label"),
            "cluster_id": result["cluster_id"],
            "quality": result["quality"],
            "assignment_margin": result["assignment_margin"],
            "distance": result["distance"],
            "ood_flag": result["is_ood"],
            "ood_reasons": result["ood_reasons"],
            "recommended_action": "review before use" if result["should_abstain"] else "use assignment",
        })
        assigned.append(record)

    token = uuid.uuid4().hex[:12]
    csv_path = settings.report_dir / f"bulk_assignment_{token}.csv"
    export = pd.DataFrame(assigned)
    if bool(get_setting(db, "pseudonymise_customers", False)):
        export = pseudonymise_frame(export, settings.token_secret)
        assigned = export.to_dict(orient="records")
    export.to_csv(csv_path, index=False)
    return {
        "status": "ok",
        "model_version": model.version,
        "total_rows": int(len(raw)),
        "valid_rows": int(len(good)),
        "invalid_rows": int(bad_mask.sum()),
        "ood_rows": int(sum(item["ood_flag"] for item in assigned)),
        "abstentions": int(sum(1 for item in prediction["rows"] if item["should_abstain"])),
        "download_token": token,
        "required_columns": features,
        "assigned": dataframe_records(pd.DataFrame(assigned), 100),
        "invalid": invalid_rows,
        "segment_counts": {
            str(key): int(value) for key, value in pd.Series([item["segment"] for item in assigned]).value_counts().items()
        },
    }


def bulk_result_file(token: str) -> Path:
    path = settings.report_dir / f"bulk_assignment_{token}.csv"
    if not path.exists() or not path.name.startswith("bulk_assignment_"):
        raise LookupError("The requested batch result is no longer available.")
    return path
