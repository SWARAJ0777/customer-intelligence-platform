"""Reproducible preprocessing shared by training and new-customer assignment."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler


class FeaturePreprocessor(BaseEstimator, TransformerMixin):
    """Signed log transform for skewed features followed by standard scaling.

    The transform is fitted once on the training customer table and persisted
    with the model, guaranteeing identical treatment of new customers.
    """

    def __init__(self, features: list[str] | None = None, skew_threshold: float = 1.0):
        self.features = list(features or [])
        self.skew_threshold = float(skew_threshold)

    def fit(self, X: pd.DataFrame, _y: Any = None) -> "FeaturePreprocessor":
        frame = self._frame(X)
        self.log_columns_: list[str] = []
        for column in self.features:
            values = frame[column].astype(float).to_numpy()
            if values.min() >= 0 and np.count_nonzero(values) > 3:
                skew = float(pd.Series(values).skew())
                if np.isfinite(skew) and skew > self.skew_threshold:
                    self.log_columns_.append(column)
        self.scaler_ = StandardScaler()
        self.scaler_.fit(self._transform_values(frame))
        return self

    def transform(self, X: pd.DataFrame) -> np.ndarray:
        return self.scaler_.transform(self._transform_values(self._frame(X)))

    def fit_transform(self, X: pd.DataFrame, y: Any = None) -> np.ndarray:  # type: ignore[override]
        return self.fit(X, y).transform(X)

    def _frame(self, X: pd.DataFrame) -> pd.DataFrame:
        frame = pd.DataFrame(X).copy()
        missing = [column for column in self.features if column not in frame.columns]
        if missing:
            raise ValueError(f"Missing required features: {', '.join(missing)}")
        return frame[self.features]

    def _transform_values(self, frame: pd.DataFrame) -> np.ndarray:
        values = np.array(frame.astype(float).to_numpy(dtype=float), copy=True)
        for column in self.log_columns_:
            index = self.features.index(column)
            values[:, index] = np.sign(values[:, index]) * np.log1p(np.abs(values[:, index]))
        return np.nan_to_num(values, nan=0.0, posinf=0.0, neginf=0.0)

    def get_feature_names_out(self) -> list[str]:
        return list(self.features)


def fit_ood_detector(scaled: np.ndarray, random_state: int = 42) -> dict[str, Any]:
    """Unsupervised out-of-distribution detector on the fitted feature space."""
    detector = IsolationForest(
        n_estimators=120,
        contamination="auto",
        random_state=random_state,
        n_jobs=-1,
    ).fit(scaled)
    return {"detector": detector}


def ood_flags(
    values: pd.DataFrame,
    features: list[str],
    scaler: FeaturePreprocessor,
    bounds: dict[str, dict[str, float]],
    detector_state: dict[str, Any],
) -> tuple[np.ndarray, list[str]]:
    """Flag unusual customers without treating them as a forced cluster choice."""
    scaled = scaler.transform(values)
    scores = detector_state["detector"].decision_function(scaled)
    outlier = scores < 0
    reasons: list[str] = []
    for index, (_, row) in enumerate(values.iterrows()):
        row_reasons: list[str] = []
        if bool(outlier[index]):
            row_reasons.append("multivariate outlier")
        for feature in features:
            limit = bounds.get(feature)
            if not limit:
                continue
            number = float(row.get(feature, 0.0))
            if number < limit["low"] or number > limit["high"]:
                row_reasons.append(f"{feature} outside training 1-99% range")
        reasons.append("; ".join(row_reasons))
    return outlier, reasons


def feature_bounds(frame: pd.DataFrame, features: list[str]) -> dict[str, dict[str, float]]:
    bounds: dict[str, dict[str, float]] = {}
    for feature in features:
        bounds[feature] = {
            "low": float(np.nanpercentile(frame[feature], 1)),
            "high": float(np.nanpercentile(frame[feature], 99)),
        }
    return bounds
