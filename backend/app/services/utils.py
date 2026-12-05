"""Small shared helpers for JSON-safe serialisation and validation."""

from __future__ import annotations

import hashlib
import math
from datetime import date, datetime
from typing import Any

import numpy as np
import pandas as pd

CUSTOMER_IDENTIFIER_COLUMNS = (
    "customer", "customer_id", "customerid", "customer number", "client_id",
)


def pseudonymise_value(value: Any, salt: str = "") -> Any:
    """Return a stable, non-reversible token for a customer identifier.

    The same input and salt always produce the same token, which keeps join
    keys usable across exports without disclosing the original identifier.
    """
    if value is None or value is pd.NA:
        return value
    try:
        if pd.isna(value):
            return value
    except (TypeError, ValueError):
        pass
    digest = hashlib.sha256(f"{salt}:{value}".encode("utf-8")).hexdigest()[:12]
    return f"cust_{digest}"


def pseudonymise_frame(frame: pd.DataFrame, salt: str = "") -> pd.DataFrame:
    """Pseudonymise any customer identifier columns present in a frame."""
    result = frame.copy()
    for column in result.columns:
        if str(column).strip().lower() in CUSTOMER_IDENTIFIER_COLUMNS:
            result[column] = result[column].map(lambda value: pseudonymise_value(value, salt))
    return result


def jsonable(value: Any) -> Any:
    """Recursively convert numpy/pandas scalars to plain Python values."""
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        return None if not math.isfinite(value) else value
    if isinstance(value, (datetime, date, pd.Timestamp)):
        return value.isoformat()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return None if not math.isfinite(value) else float(value)
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.ndarray):
        return [jsonable(item) for item in value.tolist()]
    if isinstance(value, pd.Series):
        return [jsonable(item) for item in value.tolist()]
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(item) for item in value]
    if value is pd.NA or value is pd.NaT:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return value


def safe_float(value: Any, default: float | None = None) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def dataframe_records(frame: pd.DataFrame, limit: int = 1000) -> list[dict[str, Any]]:
    """Return JSON-safe records with missing values as null."""
    subset = frame.head(max(0, min(int(limit), 100_000)))
    return jsonable(subset.to_dict(orient="records"))
