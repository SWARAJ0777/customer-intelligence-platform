"""Filter option extraction and time-series aggregation over cleaned transactions."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .cleaning import Capabilities
from .formatting import period_label, safe_ratio


def filter_options(df: pd.DataFrame, caps: Capabilities) -> dict[str, list]:
    """Return available filter values, ordered for usability."""
    options: dict[str, list] = {}

    if caps.dates:
        valid_dates = df["order_date"].dropna()
        options["date_min"] = valid_dates.min() if not valid_dates.empty else None
        options["date_max"] = valid_dates.max() if not valid_dates.empty else None

    for key in ("category", "region", "product", "customer"):
        capability = getattr(caps, key)
        if not capability or key not in df.columns:
            options[key] = []
            continue
        values = df[key].dropna().astype(str)
        if key in ("product", "customer"):
            # Offer the highest-revenue 1,000 values in filter dropdowns while
            # tables and totals still use the complete dataset.
            revenue_by_value = df.groupby(key, dropna=True)["sales"].sum().sort_values(ascending=False)
            values = list(revenue_by_value.head(1_000).index.astype(str))
        else:
            values = sorted(values.unique().tolist())
        options[key] = values
    return options


def _period_series(dates: pd.Series, granularity: str) -> pd.Series:
    if granularity == "D":
        return dates.dt.normalize()
    if granularity == "Y":
        return dates.dt.to_period("Y").dt.to_timestamp()
    return dates.dt.to_period("M").dt.to_timestamp()


def _period_end(period: pd.Timestamp, granularity: str) -> pd.Timestamp:
    if granularity == "Y":
        return pd.Timestamp(year=period.year, month=12, day=31)
    if granularity == "M":
        return period + pd.offsets.MonthEnd(0)
    return period


def time_series(df: pd.DataFrame, caps: Capabilities, granularity: str = "M") -> pd.DataFrame:
    """Aggregate revenue/profit/orders by day, month or year.

    Missing periods are not fabricated as zero. The final period is flagged
    when the data ends before the calendar period ends.
    """
    columns = ["Period", "Period Label", "Revenue", "Profit", "Orders", "Units", "Rows", "Is Partial"]
    if not caps.dates or "order_date" not in df.columns or df.empty:
        return pd.DataFrame(columns=columns)

    valid = df[df["order_date"].notna()].copy()
    if valid.empty:
        return pd.DataFrame(columns=columns)

    valid["_Period"] = _period_series(valid["order_date"], granularity)
    grouped = valid.groupby("_Period", sort=True)
    result = pd.DataFrame(
        {
            "Revenue": grouped["sales"].sum(min_count=1),
            "Rows": grouped.size(),
        }
    )

    if caps.profit and "profit" in valid.columns:
        result["Profit"] = grouped["profit"].sum(min_count=1)
        result["_Profit Revenue"] = grouped.apply(
            lambda group: group.loc[group["profit"].notna(), "sales"].sum(),
            include_groups=False,
        )
    else:
        result["Profit"] = np.nan
        result["_Profit Revenue"] = np.nan

    if caps.orders and "order_id" in valid.columns:
        result["Orders"] = grouped["order_id"].nunique()
    else:
        result["Orders"] = np.nan

    if caps.quantity and "quantity" in valid.columns:
        result["Units"] = grouped["quantity"].sum(min_count=1)
    else:
        result["Units"] = np.nan

    result = result.reset_index(names="Period").sort_values("Period").reset_index(drop=True)
    result["Period Label"] = result["Period"].map(lambda value: period_label(value, granularity))

    latest_data_date = valid["order_date"].max().normalize()
    last_period = result["Period"].iloc[-1]
    result["Is Partial"] = False
    if granularity in {"M", "Y"}:
        result.loc[result.index[-1], "Is Partial"] = bool(latest_data_date < _period_end(last_period, granularity))

    result["Margin"] = result.apply(
        lambda row: safe_ratio(row["Profit"], row["_Profit Revenue"]), axis=1
    )
    if caps.orders:
        result["Average Order Value"] = result.apply(
            lambda row: safe_ratio(row["Revenue"], row["Orders"]), axis=1
        )
    else:
        result["Average Order Value"] = np.nan
    return result
