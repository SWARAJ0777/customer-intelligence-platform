"""Consistent number, currency, percentage and date formatting."""

from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any

import pandas as pd


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def format_number(value: Any, *, compact: bool = False, decimals: int | None = None) -> str:
    """Format a number with sensible precision and an optional K/M/B suffix."""
    if _is_missing(value):
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if not math.isfinite(number):
        return "—"

    sign = "-" if number < 0 else ""
    absolute = abs(number)

    if compact and absolute >= 1_000:
        if absolute >= 1_000_000_000:
            rendered = f"{absolute / 1_000_000_000:,.2f}B"
        elif absolute >= 1_000_000:
            rendered = f"{absolute / 1_000_000:,.2f}M"
        else:
            rendered = f"{absolute / 1_000:,.1f}K"
        return f"{sign}{rendered}"

    if decimals is None:
        decimals = 0 if absolute >= 100 or float(absolute).is_integer() else 2
    return f"{sign}{absolute:,.{decimals}f}"


def format_currency(
    value: Any,
    symbol: str = "$",
    *,
    compact: bool = False,
    decimals: int | None = None,
) -> str:
    """Format a currency value, keeping the minus sign before the symbol."""
    if _is_missing(value):
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if not math.isfinite(number):
        return "—"
    if number < 0:
        rendered = format_number(abs(number), compact=compact, decimals=decimals)
        return f"-{symbol}{rendered}"
    rendered = format_number(number, compact=compact, decimals=decimals)
    return f"{symbol}{rendered}"


def format_percent(fraction: Any, *, decimals: int = 1, signed: bool = False) -> str:
    """Format a ratio (0.125) as a percentage (12.5%)."""
    if _is_missing(fraction):
        return "—"
    try:
        number = float(fraction) * 100
    except (TypeError, ValueError):
        return "—"
    if not math.isfinite(number):
        return "—"
    prefix = "+" if signed and number > 0 else ""
    return f"{prefix}{number:,.{decimals}f}%"


def format_percentage_points(points: Any, *, decimals: int = 1) -> str:
    """Format a value already expressed in percentage points."""
    if _is_missing(points):
        return "—"
    try:
        number = float(points)
    except (TypeError, ValueError):
        return "—"
    if not math.isfinite(number):
        return "—"
    prefix = "+" if number > 0 else ""
    return f"{prefix}{number:,.{decimals}f} pp"


def format_integer(value: Any) -> str:
    return format_number(value, decimals=0)


def format_units(value: Any) -> str:
    """Units can be fractional in some systems; show no decimals for whole values."""
    if _is_missing(value):
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if number.is_integer():
        return f"{number:,.0f}"
    return f"{number:,.2f}"


def format_date(value: Any, *, include_time: bool = False) -> str:
    if _is_missing(value):
        return "—"
    try:
        stamp = pd.Timestamp(value)
    except (TypeError, ValueError):
        return "—"
    if stamp.tzinfo is not None:
        stamp = stamp.tz_localize(None)
    return stamp.strftime("%d %b %Y" + (" %H:%M" if include_time else ""))


def format_date_range(start: Any, end: Any) -> str:
    if _is_missing(start) or _is_missing(end):
        return "No date data"
    start_ts, end_ts = pd.Timestamp(start), pd.Timestamp(end)
    if start_ts.year == end_ts.year:
        if start_ts.month == end_ts.month and start_ts.day == end_ts.day:
            return start_ts.strftime("%d %b %Y")
        return f"{start_ts.strftime('%d %b')} – {end_ts.strftime('%d %b %Y')}"
    return f"{start_ts.strftime('%d %b %Y')} – {end_ts.strftime('%d %b %Y')}"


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


def as_plain_date(value: Any) -> date | None:
    if _is_missing(value):
        return None
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is not None:
        stamp = stamp.tz_localize(None)
    return stamp.date()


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


def relative_change(current: Any, previous: Any) -> float | None:
    """Fractional change from previous to current; None when undefined."""
    if _is_missing(current) or _is_missing(previous):
        return None
    try:
        current_f, previous_f = float(current), float(previous)
    except (TypeError, ValueError):
        return None
    if previous_f == 0 or not math.isfinite(current_f) or not math.isfinite(previous_f):
        return None
    return (current_f - previous_f) / abs(previous_f)


def human_rows(value: Any) -> str:
    if _is_missing(value):
        return "—"
    try:
        return f"{int(value):,} rows"
    except (TypeError, ValueError):
        return "—"


def shorten(text: Any, length: int = 40) -> str:
    """Shorten labels used on chart axes while preserving the full hover value."""
    if _is_missing(text):
        return "—"
    rendered = str(text)
    if len(rendered) <= length:
        return rendered
    return rendered[: max(0, length - 1)].rstrip() + "…"


def human_file_size(num_bytes: int) -> str:
    if num_bytes >= 1_048_576:
        return f"{num_bytes / 1_048_576:.1f} MB"
    if num_bytes >= 1_024:
        return f"{num_bytes / 1_024:.0f} KB"
    return f"{num_bytes} bytes"


def format_datetime_for_report(value: datetime | None = None) -> str:
    stamp = value or datetime.now()
    return stamp.strftime("%d %b %Y, %H:%M")
