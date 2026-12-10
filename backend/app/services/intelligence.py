"""Automatic dataset understanding, schema profiling, and task suitability detection."""

from __future__ import annotations

import json
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from ..core.cleaning import Capabilities
from ..models import Dataset
from . import datasets
from .features import available_features, build_customer_features

TARGET_CANDIDATES = (
    "churn",
    "churned",
    "exited",
    "attrition",
    "revenue",
    "purchased",
    "purchase",
    "converted",
    "conversion",
    "target",
    "label",
    "y",
    "response",
)


def detect_target_columns(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Inspect a raw DataFrame for plausible supervised binary/categorical targets."""
    candidates: list[dict[str, Any]] = []
    for col in frame.columns:
        norm = str(col).strip().lower().replace(" ", "_")
        series = frame[col].dropna()
        if series.empty:
            continue
        nunique = int(series.nunique())
        is_named = any(tok == norm or tok in norm for tok in TARGET_CANDIDATES)
        if 2 <= nunique <= 5 and is_named:
            candidates.append({
                "column": str(col),
                "unique_values": nunique,
                "sample_values": [str(v) for v in series.unique()[:5]],
                "task": "binary_classification" if nunique == 2 else "multiclass_classification",
            })
    return candidates


def profile_dataset_intelligence(db: Session, dataset_id: int | None = None) -> dict[str, Any]:
    """Assess which analytical and ML tasks are genuinely supported by a dataset."""
    row: Dataset = (
        datasets.get_dataset(db, dataset_id)
        if dataset_id is not None
        else datasets.require_active_dataset(db)
    )
    caps: Capabilities = datasets.dataset_capabilities(row)
    profile = json.loads(row.profile_json)
    frame = datasets.load_cleaned(row.id) if row.status == "ready" else datasets.load_raw(row.id, db)

    n_rows = int(len(frame))
    n_cols = int(frame.shape[1])
    n_customers = int(profile.get("customers") or 0)
    span_days = 0
    if caps.dates and "order_date" in frame.columns:
        valid_dates = frame["order_date"].dropna()
        if not valid_dates.empty:
            span_days = int((valid_dates.max() - valid_dates.min()).days)

    supported_features = available_features(caps) if row.status == "ready" else []
    repeat_customers = 0
    if row.status == "ready" and caps.customer and n_customers >= 10:
        try:
            cust_df, _ = build_customer_features(frame, caps)
            repeat_customers = int((cust_df["frequency"] > 1).sum())
        except Exception:
            repeat_customers = 0

    raw_df = None
    try:
        raw_df = datasets.load_raw(row.id, db)
    except Exception:
        raw_df = frame
    target_candidates = detect_target_columns(raw_df) if raw_df is not None else []

    tasks = [
        {
            "key": "segmentation",
            "title": "Customer Segmentation (Unsupervised)",
            "supported": row.status == "ready" and caps.customer and n_customers >= 10 and len(supported_features) >= 2,
            "reason": (
                f"Supported: {n_customers:,} customers and {len(supported_features)} behavioral features."
                if (row.status == "ready" and caps.customer and n_customers >= 10)
                else "Requires a cleaned dataset with at least 10 customers and a mapped Customer ID."
            ),
            "models": ["K-Means", "MiniBatch K-Means", "Gaussian Mixture (GMM)", "Agglomerative", "DBSCAN"],
        },
        {
            "key": "behavioral_lifecycle",
            "title": "Behavioral & Lifecycle Analytics",
            "supported": row.status == "ready" and caps.customer and caps.dates,
            "reason": (
                f"Supported across {span_days:,} days of history."
                if (row.status == "ready" and caps.customer and caps.dates)
                else "Requires both Customer ID and Order Date mappings."
            ),
            "models": ["RFM Cohort Aggregation", "Descriptive Retention & Inactivity"],
        },
        {
            "key": "temporal_churn",
            "title": "Temporal Churn Risk & Purchase Propensity",
            "supported": row.status == "ready" and caps.customer and caps.dates and span_days >= 60 and n_customers >= 30 and repeat_customers >= 5,
            "reason": (
                f"Supported: {span_days:,}-day span with {n_customers:,} customers allows a leak-free temporal holdout split."
                if (row.status == "ready" and caps.customer and caps.dates and span_days >= 60 and n_customers >= 30 and repeat_customers >= 5)
                else "Requires >= 60 days of transaction history, >= 30 customers, and repeat buyers for a temporal holdout."
            ),
            "models": ["Logistic Regression (Baseline)", "Random Forest", "HistGradientBoosting"],
        },
        {
            "key": "clv_prediction",
            "title": "Future-Spend CLV Prediction (Regression)",
            "supported": row.status == "ready" and caps.customer and caps.dates and span_days >= 60 and n_customers >= 30 and repeat_customers >= 5,
            "reason": (
                f"Supported: historical RFM features predict future-window spend across {n_customers:,} customers."
                if (row.status == "ready" and caps.customer and caps.dates and span_days >= 60 and n_customers >= 30 and repeat_customers >= 5)
                else "Requires >= 60 days of transaction history and >= 30 customers with repeat purchases."
            ),
            "models": ["Ridge Regression (Baseline)", "Random Forest Regressor", "HistGradientBoosting Regressor"],
        },
        {
            "key": "supervised_classification",
            "title": "Labeled Target Classification",
            "supported": len(target_candidates) > 0 and n_rows >= 40,
            "reason": (
                f"Detected target column(s): {', '.join(c['column'] for c in target_candidates)}."
                if (len(target_candidates) > 0 and n_rows >= 40)
                else "No binary/categorical target column (e.g. Churn, Revenue, Converted) detected in source schema."
            ),
            "models": ["Logistic Regression (Baseline)", "Random Forest", "HistGradientBoosting"],
        },
    ]

    limitations: list[str] = []
    if not caps.dates:
        limitations.append("No date column mapped: temporal churn, purchase propensity, and CLV forecasting are disabled.")
    elif span_days < 60:
        limitations.append(f"Date span is {span_days} days (< 60 days): temporal holdout prediction is disabled to avoid unreliable extrapolation.")
    if not caps.customer:
        limitations.append("No Customer ID mapped: customer-level segmentation and prediction are unavailable.")
    if not caps.profit:
        limitations.append("No Profit column mapped: profitability metrics are omitted rather than estimated.")

    return {
        "dataset": {
            "id": row.id,
            "name": row.name,
            "status": row.status,
            "rows": n_rows,
            "columns": n_cols,
            "customers": n_customers,
            "span_days": span_days,
        },
        "capabilities": json.loads(row.capabilities_json) if row.capabilities_json else {},
        "supported_features": supported_features,
        "target_candidates": target_candidates,
        "tasks": tasks,
        "limitations": limitations,
    }
