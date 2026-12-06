"""Shared period and safe ratio formatting helpers."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def period_label(value: Any, granularity: str) -> str:
    """Turn a period timestamp into a readable label."""
    if _is_missing(value):
        return "—"
    stamp = pd.Timestamp(value)
    if granularity == "D":
        return stamp.strftime("%d %b %Y")
    if granularity == "Y":
        return stamp.strftime("%Y")
    return stamp.strftime("%b %Y")


def safe_ratio(numerator: Any, denominator: Any) -> float | None:
    """Divide without raising, returning None for unusable denominators."""
    if _is_missing(numerator) or _is_missing(denominator):
        return None
    try:
        num, den = float(numerator), float(denominator)
    except (TypeError, ValueError):
        return None
    if den == 0 or not math.isfinite(num) or not math.isfinite(den):
        return None
    return num / den
