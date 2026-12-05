"""Cohort, acquisition, repeat-purchase and descriptive churn indicators."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from . import analytics
from .system import get_setting
from .utils import jsonable


def _cohort_table(frame: pd.DataFrame) -> tuple[list[dict[str, Any]], list[str]]:
    if frame.empty or "order_date" not in frame.columns or "customer" not in frame.columns:
        return [], []
    work = frame[frame["order_date"].notna() & frame["customer"].notna()].copy()
    if work.empty:
        return [], []
    work["month"] = work["order_date"].dt.to_period("M")
    first = work.groupby("customer")["month"].min().rename("cohort")
    work = work.join(first, on="customer")
    work["period_index"] = (work["month"].dt.year - work["cohort"].dt.year) * 12 + (
        work["month"].dt.month - work["cohort"].dt.month
    )
    cohorts = work.groupby("cohort")["customer"].nunique()
    active = work.groupby(["cohort", "period_index"])["customer"].nunique().unstack(fill_value=0)
    max_index = min(int(active.columns.max()) if len(active.columns) else 0, 23)
    rows: list[dict[str, Any]] = []
    for cohort, size in cohorts.items():
        row: dict[str, Any] = {"cohort": str(cohort), "size": int(size)}
        for index in range(0, max_index + 1):
            count = int(active.loc[cohort, index]) if index in active.columns else 0
            row[f"m{index}"] = count
            row[f"r{index}"] = round(count / int(size), 4) if size else 0.0
        rows.append(row)
    return rows, [f"m{i}" for i in range(0, max_index + 1)]


def lifecycle_analysis(db: Session, filters: dict[str, Any]) -> dict[str, Any]:
    frame, customers, labels, context = analytics.apply_filters(db, filters)
    caps = context["caps"]
    if frame.empty or customers.empty:
        return {"empty": True, "message": "No customers match the current filters."}

    inactivity_days = int(get_setting(db, "inactivity_days", 90) or 90)
    frequency = customers["frequency"]
    one_time = int((frequency <= 1).sum())
    repeat = int((frequency > 1).sum())
    monthly = (
        frame.assign(month=frame["order_date"].dt.to_period("M"))
        .groupby("month")["customer"].nunique()
        if caps.dates and "order_date" in frame.columns
        else pd.Series(dtype=int)
    )
    acquisition = [{"month": str(period), "active_customers": int(value)} for period, value in monthly.items()]
    cohort_rows, cohort_months = _cohort_table(frame)

    recency = customers.get("recency_days", pd.Series(dtype=float))
    inactive = int((recency > inactivity_days).sum()) if not recency.empty else 0
    lifespan = customers.get("lifetime_days", pd.Series(dtype=float))
    median_lifespan = float(lifespan.median()) if not lifespan.empty else None

    # Explicitly descriptive CLV extrapolation: average monthly order rate x
    # average order value x 12 months. No predictive model is fitted.
    clv = None
    span_days = (frame["order_date"].max() - frame["order_date"].min()).days if caps.dates and "order_date" in frame.columns else 0
    if span_days >= 180 and "orders_per_active_month" in customers:
        clv = float((customers["orders_per_active_month"] * customers["aov"] * 12).median())

    frequency_buckets = [
        {"bucket": "1 order", "customers": int((frequency <= 1).sum())},
        {"bucket": "2-3 orders", "customers": int(((frequency >= 2) & (frequency <= 3)).sum())},
        {"bucket": "4-10 orders", "customers": int(((frequency >= 4) & (frequency <= 10)).sum())},
        {"bucket": "11+ orders", "customers": int((frequency >= 11).sum())},
    ]
    revenue_by_frequency = float(customers.loc[frequency > 1, "monetary"].sum()) if "monetary" in customers else 0.0
    total_revenue = float(customers["monetary"].sum()) if "monetary" in customers else 0.0
    return jsonable({
        "empty": False,
        "acquisition": acquisition,
        "cohorts": cohort_rows,
        "cohort_months": cohort_months,
        "repeat_summary": {
            "one_time_customers": one_time,
            "repeat_customers": repeat,
            "repeat_rate": repeat / max(1, len(customers)),
            "repeat_revenue_share": revenue_by_frequency / total_revenue if total_revenue else 0.0,
        },
        "frequency_buckets": frequency_buckets,
        "churn_indicator": {
            "inactivity_window_days": inactivity_days,
            "inactive_customers": inactive,
            "inactive_share": inactive / max(1, len(customers)),
            "interpretation": (
                "Descriptive inactivity indicator only. A customer is not labelled churned: "
                "purchase cadence varies by category, and a long gap can be normal."
            ),
            "basis": f"Recency greater than the configured {inactivity_days}-day window.",
        },
        "lifetime": {
            "median_observed_lifetime_days": median_lifespan,
            "estimated_12_month_value": clv,
            "method": (
                "Descriptive extrapolation: median of (orders per active month x average order value x 12). "
                "Not a predictive lifetime-value model."
            ),
            "data_span_days": int(span_days),
        },
        "segments": [
            {"segment": str(segment), "customers": int(len(group)),
             "repeat_rate": float((group["frequency"] > 1).mean())}
            for segment, group in customers.groupby("segment", dropna=False)
        ] if "segment" in customers else [],
    })
