"""Supervised classification, temporal churn/propensity, and CLV regression pipelines.

Every predictive task uses strict train/validation/test separation and compares
against a transparent linear baseline before reporting held-out test metrics.
"""

from __future__ import annotations

import time
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    root_mean_squared_error,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sqlalchemy.orm import Session

from ..config import settings
from . import datasets
from .features import build_customer_features
from .utils import jsonable


def _build_preprocessor(X: pd.DataFrame) -> ColumnTransformer:
    numeric_cols = [c for c in X.columns if pd.api.types.is_numeric_dtype(X[c])]
    cat_cols = [c for c in X.columns if c not in numeric_cols]
    transformers = []
    if numeric_cols:
        transformers.append(
            (
                "num",
                Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]),
                numeric_cols,
            )
        )
    if cat_cols:
        transformers.append(
            (
                "cat",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="most_frequent")),
                        ("ohe", OneHotEncoder(handle_unknown="ignore", max_categories=20, sparse_output=False)),
                    ]
                ),
                cat_cols,
            )
        )
    return ColumnTransformer(transformers=transformers, remainder="drop")


def _classification_metrics(y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5) -> dict[str, Any]:
    y_pred = (y_prob >= threshold).astype(int)
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    return {
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4) if len(np.unique(y_true)) > 1 else None,
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4) if len(np.unique(y_true)) > 1 else None,
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "brier_score": round(float(brier_score_loss(y_true, y_prob)), 4),
        "confusion_matrix": [[int(cm[0, 0]), int(cm[0, 1])], [int(cm[1, 0]), int(cm[1, 1])]],
        "positive_rate": round(float(np.mean(y_true)), 4),
    }


def train_and_evaluate_classifier(
    X: pd.DataFrame,
    y: pd.Series,
    *,
    seed: int = 42,
) -> dict[str, Any]:
    """Train Logistic baseline vs RF vs HistGradientBoosting with 60/20/20 stratified split."""
    if len(X) < 30 or y.nunique() < 2:
        raise ValueError("At least 30 rows and 2 target classes are required for classification.")
    min_class = int(y.value_counts().min())
    if min_class < 5:
        raise ValueError(f"Minority class has only {min_class} samples; at least 5 are required for stratified splitting.")

    X_temp, X_test, y_temp, y_test = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=seed
    )
    X_train, X_val, y_train, y_val = train_test_split(
        X_temp, y_temp, test_size=0.25, stratify=y_temp, random_state=seed
    )

    candidates = {
        "logistic_regression_baseline": LogisticRegression(max_iter=1000, class_weight="balanced", random_state=seed),
        "random_forest": RandomForestClassifier(
            n_estimators=120, max_depth=10, min_samples_leaf=3, class_weight="balanced", random_state=seed, n_jobs=-1
        ),
        "hist_gradient_boosting": HistGradientBoostingClassifier(
            max_iter=120, max_depth=6, learning_rate=0.08, class_weight="balanced", random_state=seed
        ),
    }

    val_results: list[dict[str, Any]] = []
    fitted: dict[str, Pipeline] = {}
    for name, est in candidates.items():
        pipe = Pipeline([("prep", _build_preprocessor(X_train)), ("model", est)])
        pipe.fit(X_train, y_train)
        val_prob = pipe.predict_proba(X_val)[:, 1]
        metrics = _classification_metrics(y_val.to_numpy(), val_prob)
        val_results.append({"model": name, "validation": metrics})
        fitted[name] = pipe

    val_results.sort(key=lambda item: (item["validation"]["roc_auc"] or 0.0, item["validation"]["pr_auc"] or 0.0), reverse=True)
    best_name = val_results[0]["model"]
    best_pipe = fitted[best_name]
    baseline_pipe = fitted["logistic_regression_baseline"]

    train_prob = best_pipe.predict_proba(X_train)[:, 1]
    test_prob = best_pipe.predict_proba(X_test)[:, 1]
    base_test_prob = baseline_pipe.predict_proba(X_test)[:, 1]

    test_metrics = _classification_metrics(y_test.to_numpy(), test_prob)
    train_metrics = _classification_metrics(y_train.to_numpy(), train_prob)
    baseline_test = _classification_metrics(y_test.to_numpy(), base_test_prob)

    perm = permutation_importance(best_pipe, X_test, y_test, n_repeats=5, random_state=seed, scoring="roc_auc")
    importance = sorted(
        [
            {"feature": str(col), "importance": round(float(val), 4)}
            for col, val in zip(X_test.columns, perm.importances_mean)
        ],
        key=lambda item: -abs(item["importance"]),
    )[:10]

    # Refit selected model configuration on train+val for final inference while keeping test metrics untouched.
    final_pipe = Pipeline([("prep", _build_preprocessor(X_temp)), ("model", candidates[best_name])])
    final_pipe.fit(X_temp, y_temp)

    return {
        "selected_model": best_name,
        "split": {"train": len(X_train), "validation": len(X_val), "test": len(X_test)},
        "train_metrics": train_metrics,
        "test_metrics": test_metrics,
        "baseline_test_metrics": baseline_test,
        "validation_comparison": val_results,
        "feature_importance": importance,
        "pipeline": final_pipe,
    }


def train_and_evaluate_regressor(
    X: pd.DataFrame,
    y: pd.Series,
    *,
    seed: int = 42,
) -> dict[str, Any]:
    """Train Ridge baseline vs RF vs HistGradientBoosting for continuous CLV spend."""
    if len(X) < 30:
        raise ValueError("At least 30 rows are required for regression.")
    X_temp, X_test, y_temp, y_test = train_test_split(X, y, test_size=0.20, random_state=seed)
    X_train, X_val, y_train, y_val = train_test_split(X_temp, y_temp, test_size=0.25, random_state=seed)

    candidates = {
        "ridge_baseline": Ridge(alpha=1.0),
        "random_forest_regressor": RandomForestRegressor(
            n_estimators=120, max_depth=10, min_samples_leaf=3, random_state=seed, n_jobs=-1
        ),
        "hist_gradient_boosting_regressor": HistGradientBoostingRegressor(
            max_iter=120, max_depth=6, learning_rate=0.08, random_state=seed
        ),
    }

    val_results: list[dict[str, Any]] = []
    fitted: dict[str, Pipeline] = {}
    for name, est in candidates.items():
        pipe = Pipeline([("prep", _build_preprocessor(X_train)), ("model", est)])
        pipe.fit(X_train, y_train)
        pred_val = np.clip(pipe.predict(X_val), 0.0, None)
        val_results.append({
            "model": name,
            "validation": {
                "mae": round(float(mean_absolute_error(y_val, pred_val)), 2),
                "rmse": round(float(root_mean_squared_error(y_val, pred_val)), 2),
                "r2": round(float(r2_score(y_val, pred_val)), 4),
            },
        })
        fitted[name] = pipe

    val_results.sort(key=lambda item: item["validation"]["rmse"])
    best_name = val_results[0]["model"]
    best_pipe = fitted[best_name]
    base_pipe = fitted["ridge_baseline"]

    pred_test = np.clip(best_pipe.predict(X_test), 0.0, None)
    pred_base = np.clip(base_pipe.predict(X_test), 0.0, None)
    residuals = y_test.to_numpy() - pred_test

    perm = permutation_importance(best_pipe, X_test, y_test, n_repeats=5, random_state=seed, scoring="neg_root_mean_squared_error")
    importance = sorted(
        [
            {"feature": str(col), "importance": round(float(val), 4)}
            for col, val in zip(X_test.columns, perm.importances_mean)
        ],
        key=lambda item: -abs(item["importance"]),
    )[:10]

    final_pipe = Pipeline([("prep", _build_preprocessor(X_temp)), ("model", candidates[best_name])])
    final_pipe.fit(X_temp, y_temp)

    return {
        "selected_model": best_name,
        "split": {"train": len(X_train), "validation": len(X_val), "test": len(X_test)},
        "test_metrics": {
            "mae": round(float(mean_absolute_error(y_test, pred_test)), 2),
            "rmse": round(float(root_mean_squared_error(y_test, pred_test)), 2),
            "r2": round(float(r2_score(y_test, pred_test)), 4),
            "residual_mean": round(float(np.mean(residuals)), 2),
            "residual_std": round(float(np.std(residuals)), 2),
        },
        "baseline_test_metrics": {
            "mae": round(float(mean_absolute_error(y_test, pred_base)), 2),
            "rmse": round(float(root_mean_squared_error(y_test, pred_base)), 2),
            "r2": round(float(r2_score(y_test, pred_base)), 4),
        },
        "validation_comparison": val_results,
        "feature_importance": importance,
        "pipeline": final_pipe,
    }


def run_temporal_predictive_suite(db: Session, dataset_id: int | None = None) -> dict[str, Any]:
    """Train & evaluate temporal purchase propensity, churn risk, and future-spend CLV."""
    started = time.perf_counter()
    row = datasets.get_dataset(db, dataset_id) if dataset_id is not None else datasets.require_active_dataset(db)
    if row.status != "ready":
        raise ValueError("Dataset must be cleaned and ready before running predictive models.")
    caps = datasets.dataset_capabilities(row)
    if not (caps.customer and caps.dates):
        raise ValueError("Both Customer ID and Order Date mappings are required for temporal prediction.")

    frame = datasets.load_cleaned(row.id)
    valid = frame[frame["order_date"].notna() & frame["customer"].notna()].copy()
    date_min = valid["order_date"].min()
    date_max = valid["order_date"].max()
    span_days = int((date_max - date_min).days)
    if span_days < 60:
        raise ValueError(f"Date span is {span_days} days; at least 60 days are required for a temporal holdout.")

    cutoff = date_min + pd.Timedelta(days=max(30, int(span_days * 0.67)))
    if (date_max - cutoff).days < 20:
        cutoff = date_max - pd.Timedelta(days=20)

    obs_frame = valid[valid["order_date"] <= cutoff].copy()
    fut_frame = valid[valid["order_date"] > cutoff].copy()
    obs_features, _ = build_customer_features(obs_frame, caps, reference_date=cutoff)
    if len(obs_features) < 30:
        raise ValueError("At least 30 customers in the observation window are required.")

    fut_spend = fut_frame.groupby("customer")["sales"].sum().clip(lower=0.0)
    y_purchase = obs_features.index.to_series().isin(set(fut_spend.index)).astype(int)
    y_spend = obs_features.index.to_series().map(fut_spend).fillna(0.0).astype(float)

    seed = int(settings.random_state)
    propensity_res = train_and_evaluate_classifier(obs_features, y_purchase, seed=seed)
    clv_res = train_and_evaluate_regressor(obs_features, y_spend, seed=seed)

    full_features, _ = build_customer_features(valid, caps, reference_date=date_max)
    aligned = full_features[obs_features.columns]
    purchase_probs = propensity_res["pipeline"].predict_proba(aligned)[:, 1]
    future_spend_preds = np.clip(clv_res["pipeline"].predict(aligned), 0.0, None)

    customer_rows: list[dict[str, Any]] = []
    for cust_id, p_buy, pred_val, hist_mon, hist_freq, hist_rec in zip(
        aligned.index,
        purchase_probs,
        future_spend_preds,
        aligned["monetary"],
        aligned["frequency"],
        aligned.get("recency_days", pd.Series(0.0, index=aligned.index)),
    ):
        churn_risk = float(1.0 - p_buy)
        band = "high" if churn_risk >= 0.70 else "medium" if churn_risk >= 0.40 else "low"
        customer_rows.append({
            "customer": str(cust_id),
            "historical_monetary": round(float(hist_mon), 2),
            "historical_frequency": int(hist_freq),
            "recency_days": round(float(hist_rec), 1),
            "purchase_probability": round(float(p_buy), 4),
            "churn_risk": round(churn_risk, 4),
            "risk_band": band,
            "predicted_future_spend": round(float(pred_val), 2),
        })

    customer_rows.sort(key=lambda item: -item["predicted_future_spend"])
    high_risk_count = sum(1 for item in customer_rows if item["risk_band"] == "high")

    return jsonable({
        "dataset": {"id": row.id, "name": row.name, "customers_scored": len(customer_rows)},
        "temporal_window": {
            "observation_start": date_min.isoformat(),
            "cutoff_date": cutoff.isoformat(),
            "future_end": date_max.isoformat(),
            "observation_days": int((cutoff - date_min).days),
            "future_days": int((date_max - cutoff).days),
        },
        "propensity_churn": {
            k: v for k, v in propensity_res.items() if k != "pipeline"
        },
        "clv_regression": {
            k: v for k, v in clv_res.items() if k != "pipeline"
        },
        "summary": {
            "customers_scored": len(customer_rows),
            "high_churn_risk_customers": high_risk_count,
            "high_churn_risk_share": round(high_risk_count / max(1, len(customer_rows)), 4),
            "mean_purchase_probability": round(float(np.mean(purchase_probs)), 4),
            "total_predicted_future_spend": round(float(np.sum(future_spend_preds)), 2),
        },
        "predictions": customer_rows[:250],
        "runtime_seconds": round(time.perf_counter() - started, 2),
        "caveats": [
            "Temporal holdout splits transaction history at the cutoff date so future outcomes never leak into observation features.",
            "CLV and churn risk are statistical estimates conditioned on observed purchasing behavior, not causal guarantees.",
            "Permutation importance measures predictive association on held-out test customers.",
        ],
    })


def run_supervised_target_pipeline(
    db: Session,
    target_column: str,
    dataset_id: int | None = None,
) -> dict[str, Any]:
    """Train and evaluate a supervised binary classifier on an uploaded tabular target column."""
    started = time.perf_counter()
    row = datasets.get_dataset(db, dataset_id) if dataset_id is not None else datasets.require_active_dataset(db)
    raw = datasets.load_raw(row.id, db)
    if target_column not in raw.columns:
        raise ValueError(f"Target column '{target_column}' was not found in dataset.")

    working = raw[raw[target_column].notna()].copy()
    y_raw = working[target_column].astype(str).str.strip()
    unique_vals = sorted(y_raw.unique().tolist())
    if len(unique_vals) != 2:
        raise ValueError(f"Target '{target_column}' has {len(unique_vals)} classes; binary classification requires 2.")

    pos_tokens = {"1", "true", "yes", "y", "churn", "churned", "positive"}
    pos_label = next((v for v in unique_vals if v.lower() in pos_tokens), unique_vals[-1])
    y = (y_raw == pos_label).astype(int)

    drop_cols = {target_column}
    for col in working.columns:
        if col == target_column:
            continue
        low = str(col).lower()
        if any(tok in low for tok in ("id", "uuid", "email", "phone", "date", "timestamp")) and working[col].nunique() > 0.8 * len(working):
            drop_cols.add(col)

    X = working[[c for c in working.columns if c not in drop_cols]].copy()
    for col in X.columns:
        converted = pd.to_numeric(X[col], errors="coerce")
        if converted.notna().mean() >= 0.85:
            X[col] = converted

    result = train_and_evaluate_classifier(X, y, seed=int(settings.random_state))
    return jsonable({
        "dataset": {"id": row.id, "name": row.name, "rows": len(X)},
        "target_column": target_column,
        "positive_label": pos_label,
        "classes": unique_vals,
        "evaluation": {k: v for k, v in result.items() if k != "pipeline"},
        "runtime_seconds": round(time.perf_counter() - started, 2),
    })
