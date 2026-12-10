"""Dashboard analytics computed from the active dataset and active model.

Every figure is derived at request time from the cleaned transactions; no
dashboard value is hardcoded. Filters are applied once and reused across KPIs
and charts so the page stays internally consistent.
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..core import analytics as core_analytics
from ..core.cleaning import Capabilities
from ..models import CustomerPrediction, Dataset, ModelVersion, SegmentLabel
from . import datasets, ml
from .features import build_customer_features
from .system import get_setting
from .utils import dataframe_records, jsonable, safe_float


def _context(db: Session) -> tuple[Dataset, pd.DataFrame, Capabilities, ModelVersion | None, dict[int, str]]:
    dataset = datasets.require_active_dataset(db)
    frame = datasets.load_cleaned(dataset.id)
    caps = datasets.dataset_capabilities(dataset)
    model = ml.get_active_model(db)
    labels: dict[int, str] = {}
    if model is not None:
        labels = {
            row.cluster_id: row.label
            for row in db.scalars(select(SegmentLabel).where(SegmentLabel.model_version_id == model.id)).all()
        }
    return dataset, frame, caps, model, labels


def _reference(db: Session, model: ModelVersion | None, frame: pd.DataFrame, caps: Capabilities):
    if model is not None:
        try:
            return ml.load_bundle(model).get("reference_date")
        except Exception:
            pass
    return frame["order_date"].max() if caps.dates and "order_date" in frame.columns else None


def apply_filters(
    db: Session,
    filters: dict[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame, dict[int, str], dict[str, Any]]:
    """Return filtered transactions, filtered customers, segment labels and metadata."""
    dataset, frame, caps, model, labels = _context(db)
    reference = _reference(db, model, frame, caps)

    working = frame
    if caps.dates and "order_date" in frame.columns:
        if filters.get("date_start"):
            working = working[working["order_date"] >= pd.Timestamp(filters["date_start"]).normalize()]
        if filters.get("date_end"):
            working = working[working["order_date"] < pd.Timestamp(filters["date_end"]).normalize() + pd.Timedelta(days=1)]
    for key in ("category", "product", "region"):
        selected = filters.get(f"{key}s") or filters.get(key)
        if selected and key in working.columns:
            values = [str(value) for value in selected]
            working = working[working[key].astype(str).isin(values)]

    if working.empty:
        return working, pd.DataFrame(columns=["customer", "recency_days", "frequency", "monetary", "aov"]), labels, {
            "dataset": dataset, "caps": caps, "model": model, "reference": reference, "filtered": True,
        }

    if not caps.customer or "customer" not in working.columns or working["customer"].isna().all():
        empty_cust = pd.DataFrame(columns=["recency_days", "frequency", "monetary", "aov"])
        return working, empty_cust, labels, {
            "dataset": dataset, "caps": caps, "model": model, "reference": reference, "filtered": True,
        }

    customers, _ = build_customer_features(working, caps, reference_date=reference)
    if model is not None and model.dataset_id == dataset.id:
        predictions = db.scalars(
            select(CustomerPrediction).where(
                CustomerPrediction.dataset_id == dataset.id,
                CustomerPrediction.model_version_id == model.id,
            )
        ).all()
        cluster_by_customer = {row.customer_id: row.cluster_id for row in predictions}
        customers["cluster_id"] = customers.index.map(cluster_by_customer)
        customers["segment"] = customers["cluster_id"].map(labels)
    else:
        customers["cluster_id"] = np.nan
        customers["segment"] = "Unsegmented"

    selected_segments = filters.get("segments")
    if selected_segments:
        choices = {str(value) for value in selected_segments}
        customers = customers[customers["segment"].astype(str).isin(choices) | customers["cluster_id"].astype(str).isin(choices)]

    spending_min = safe_float(filters.get("spending_min"))
    spending_max = safe_float(filters.get("spending_max"))
    if spending_min is not None:
        customers = customers[customers["monetary"] >= spending_min]
    if spending_max is not None:
        customers = customers[customers["monetary"] <= spending_max]
    freq_min = safe_float(filters.get("frequency_min"))
    freq_max = safe_float(filters.get("frequency_max"))
    if freq_min is not None:
        customers = customers[customers["frequency"] >= freq_min]
    if freq_max is not None:
        customers = customers[customers["frequency"] <= freq_max]
    activity = safe_float(filters.get("max_recency_days"))
    if activity is not None and "recency_days" in customers.columns:
        customers = customers[customers["recency_days"] <= activity]

    selected_customers = set(customers.index.astype(str))
    working = working[working["customer"].astype(str).isin(selected_customers)]
    return working, customers, labels, {
        "dataset": dataset, "caps": caps, "model": model, "reference": reference, "filtered": True,
    }


def _histogram(series: pd.Series, bins: int | list[float]) -> list[dict[str, Any]]:
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        return []
    counts, edges = np.histogram(values, bins=bins)
    return [
        {"bin": f"{edges[i]:.2f}-{edges[i + 1]:.2f}", "start": float(edges[i]),
         "end": float(edges[i + 1]), "count": int(counts[i])}
        for i in range(len(counts))
    ]


def dashboard_with_context(
    db: Session, filters: dict[str, Any]
) -> tuple[dict[str, Any], pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Compute dashboard payload and return filtered frames to avoid duplicate filtering."""
    frame, customers, labels, context = apply_filters(db, filters)
    caps: Capabilities = context["caps"]
    dataset: Dataset = context["dataset"]

    if frame.empty:
        payload = {
            "empty": True,
            "message": "No records match the current filters. Adjust or clear the filters to see results.",
            "dataset": {"id": dataset.id, "name": dataset.name},
            "kpis": {}, "charts": {}, "filters_applied": filters,
        }
        return payload, frame, customers, context

    revenue = float(frame["sales"].sum())
    n_customers = int(len(customers))
    orders = int(frame["order_id"].nunique()) if caps.orders and "order_id" in frame.columns else int(len(frame))
    kpis = {
        "total_customers": n_customers,
        "total_segments": int(customers["segment"].nunique()) if (not customers.empty and "segment" in customers) else 0,
        "total_revenue": revenue,
        "avg_customer_value": (revenue / n_customers) if n_customers else 0.0,
        "average_order_value": revenue / orders if orders else 0.0,
        "repeat_customer_rate": float((customers["frequency"] > 1).mean()) if (not customers.empty and "frequency" in customers) else None,
        "transactions": int(len(frame)),
        "orders": orders,
        "currency": (
            get_setting(db, "currency_symbol", None)
            or json.loads(dataset.profile_json).get("currency")
            or settings.default_currency
        ),
    }

    by_segment = []
    if not customers.empty:
        for segment, group in customers.groupby("segment", dropna=False):
            seg_revenue = float(group["monetary"].sum())
            by_segment.append({
                "segment": str(segment),
                "customers": int(len(group)),
                "revenue": seg_revenue,
                "revenue_share": seg_revenue / revenue if revenue else 0.0,
                "avg_frequency": float(group["frequency"].mean()) if "frequency" in group else 0.0,
                "avg_recency": float(group["recency_days"].mean()) if "recency_days" in group else 0.0,
                "avg_aov": float(group["aov"].mean()) if "aov" in group else 0.0,
            })
        by_segment.sort(key=lambda row: -row["revenue"])
        if by_segment:
            kpis["highest_value_segment"] = by_segment[0]["segment"]

    trend = core_analytics.time_series(frame, caps, "M")
    trend_rows = jsonable(trend[["Period Label", "Revenue", "Orders", "Is Partial"]].to_dict(orient="records")) if not trend.empty else []

    def dimension_sum(column: str) -> list[dict[str, Any]]:
        if column not in frame.columns:
            return []
        grouped = frame.groupby(column, dropna=True)["sales"].sum().sort_values(ascending=False).head(12)
        total = float(grouped.sum())
        return [{"name": str(name), "revenue": float(value), "share": float(value) / total if total else 0.0}
                for name, value in grouped.items()]

    rank = customers.sort_values("monetary", ascending=False).copy()
    rank["cumulative_share"] = rank["monetary"].cumsum() / max(float(rank["monetary"].sum()), 1e-12)
    top_customers = [
        {"customer": str(customer), "monetary": float(row["monetary"]),
         "frequency": float(row["frequency"]), "segment": str(row.get("segment", "Unsegmented"))}
        for customer, row in rank.head(15).iterrows()
    ]

    activity_bins = [0, 30, 60, 90, 180, 365, 730, 100000]
    frequency_bins = [0, 1, 2, 3, 5, 10, 20, 50, 100000]
    charts = {
        "segment_distribution": by_segment,
        "revenue_trend": trend_rows,
        "category_revenue": dimension_sum("category"),
        "region_revenue": dimension_sum("region"),
        "product_revenue": dimension_sum("product"),
        "recency_distribution": _histogram(customers.get("recency_days", pd.Series(dtype=float)), activity_bins),
        "frequency_distribution": _histogram(customers.get("frequency", pd.Series(dtype=float)), frequency_bins),
        "monetary_distribution": _histogram(customers.get("monetary", pd.Series(dtype=float)), 12),
        "top_customers": top_customers,
        "concentration": [
            {"rank": index + 1, "cumulative_share": float(row["cumulative_share"])}
            for index, (_, row) in enumerate(rank.head(100).iterrows())
        ],
        "segment_spend": [
            {"segment": row["segment"], "avg_aov": row["avg_aov"], "avg_frequency": row["avg_frequency"],
             "avg_recency": row["avg_recency"]}
            for row in by_segment
        ],
        "lifecycle": _lifecycle_buckets(customers),
        "category_by_segment": _category_by_segment(frame, customers, caps),
    }
    payload = {
        "empty": False,
        "dataset": {"id": dataset.id, "name": dataset.name, "rows": len(frame)},
        "model": {"version": context["model"].version, "algorithm": context["model"].algorithm} if context["model"] else None,
        "analysis_period": {
            "start": frame["order_date"].min().isoformat() if caps.dates and "order_date" in frame.columns else None,
            "end": frame["order_date"].max().isoformat() if caps.dates and "order_date" in frame.columns else None,
            "reference_date": context["reference"],
        },
        "kpis": jsonable(kpis),
        "charts": jsonable(charts),
        "filters_applied": filters,
    }
    return payload, frame, customers, context


def dashboard(db: Session, filters: dict[str, Any]) -> dict[str, Any]:
    payload, _, _, _ = dashboard_with_context(db, filters)
    return payload


def _lifecycle_buckets(customers: pd.DataFrame) -> list[dict[str, Any]]:
    if "lifetime_days" not in customers.columns:
        return []
    bins = [0, 90, 180, 365, 730, 100000]
    labels = ["0-3 months", "3-6 months", "6-12 months", "1-2 years", "2+ years"]
    cut = pd.cut(customers["lifetime_days"], bins=bins, labels=labels, right=False)
    counts = cut.value_counts().reindex(labels, fill_value=0)
    return [{"stage": label, "customers": int(count)} for label, count in counts.items()]


def _category_by_segment(frame: pd.DataFrame, customers: pd.DataFrame, caps: Capabilities) -> list[dict[str, Any]]:
    if not caps.category or "category" not in frame.columns or "segment" not in customers.columns:
        return []
    mapping = customers["segment"].to_dict()
    working = frame[frame["customer"].astype(str).isin(mapping.keys())].copy()
    working["segment"] = working["customer"].astype(str).map(mapping)
    top = working["category"].value_counts().head(6).index.tolist()
    working = working[working["category"].isin(top)]
    grouped = working.groupby(["segment", "category"], observed=True)["sales"].sum().reset_index()
    return jsonable(grouped.to_dict(orient="records"))


def customers_table(db: Session, filters: dict[str, Any], *, search: str = "", sort: str = "monetary",
                    order: str = "desc", offset: int = 0, limit: int = 50) -> dict[str, Any]:
    _, customers, _, _ = apply_filters(db, filters)
    if customers.empty:
        return {"total": 0, "rows": [], "columns": []}
    if search:
        customers = customers[customers.index.astype(str).str.contains(search, case=False, regex=False, na=False)]
    sort = sort if sort in customers.columns else "monetary"
    customers = customers.sort_values(sort, ascending=str(order).lower() != "desc")
    total = int(len(customers))
    page = customers.iloc[max(0, offset): max(0, offset) + min(int(limit), 500)]
    rows = [{"customer": str(customer), **jsonable(row.to_dict())} for customer, row in page.iterrows()]
    return {"total": total, "offset": offset, "limit": min(int(limit), 500),
            "columns": list(customers.columns), "rows": rows}
