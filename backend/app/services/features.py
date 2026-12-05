"""Customer-level feature engineering (RFM and behavioural extensions).

Transactions are never clustered directly. Every feature is aggregated to one
row per customer so clustering compares customers, not purchases.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

from ..core.cleaning import Capabilities


@dataclass(frozen=True)
class FeatureSpec:
    name: str
    label: str
    description: str
    requires: tuple[str, ...] = ()


FEATURE_SPECS: tuple[FeatureSpec, ...] = (
    FeatureSpec("recency_days", "Recency (days)", "Days between the analysis reference date and the customer's last purchase. Reference date defaults to the newest transaction in the dataset, not today.", ("dates",)),
    FeatureSpec("frequency", "Frequency", "Number of distinct valid orders (or line items when no order ID is available).", ()),
    FeatureSpec("monetary", "Monetary", "Net revenue attributed to the customer, including returns.", ()),
    FeatureSpec("aov", "Average order value", "Net revenue divided by the number of orders.", ()),
    FeatureSpec("total_quantity", "Units purchased", "Total units bought; negative quantities are retained as returns.", ("quantity",)),
    FeatureSpec("lifetime_days", "Lifetime (days)", "Days between the customer's first and last purchase in this dataset.", ("dates",)),
    FeatureSpec("active_months", "Active months", "Number of distinct calendar months with at least one purchase.", ("dates",)),
    FeatureSpec("orders_per_active_month", "Orders per active month", "Purchase frequency normalised by the number of active months.", ("dates",)),
    FeatureSpec("purchase_consistency", "Purchase consistency", "1 / (1 + coefficient of variation of monthly order counts). Higher means more regular purchasing.", ("dates",)),
    FeatureSpec("avg_discount", "Average discount", "Mean discount rate on the customer's line items with a valid discount value.", ("discount",)),
    FeatureSpec("return_rate", "Return rate", "Absolute negative revenue divided by positive revenue. Zero when no positive revenue exists.", ()),
    FeatureSpec("avg_unit_price", "Average unit price", "Mean unit price across the customer's line items.", ("unit_price",)),
    FeatureSpec("product_variety", "Product variety", "Number of distinct products purchased.", ("product",)),
    FeatureSpec("category_variety", "Category variety", "Number of distinct categories purchased.", ("category",)),
    FeatureSpec("profit_total", "Total profit", "Sum of mapped profit; available only when genuine profit data exists.", ("profit",)),
)

FEATURE_MAP = {spec.name: spec for spec in FEATURE_SPECS}
DEFAULT_FEATURES = [
    "recency_days", "frequency", "monetary", "aov", "total_quantity",
    "lifetime_days", "purchase_consistency", "avg_discount", "return_rate",
]


def available_features(caps: Capabilities) -> list[str]:
    allowed = {"dates", "quantity", "discount", "unit_price", "product", "category", "profit"}
    return [
        spec.name for spec in FEATURE_SPECS
        if all((need in allowed and getattr(caps, need, False)) if need != "dates" else caps.dates
               for need in spec.requires)
    ]


def build_customer_features(
    frame: pd.DataFrame,
    caps: Capabilities,
    *,
    reference_date: str | datetime | pd.Timestamp | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Aggregate a cleaned transaction table into one row per customer."""
    if "customer" not in frame.columns or frame["customer"].isna().all():
        raise ValueError("A mapped customer identifier is required for segmentation.")
    if frame.empty:
        raise ValueError("The cleaned dataset contains no transactions.")

    ref = pd.Timestamp(reference_date) if reference_date is not None else (
        frame["order_date"].max() if caps.dates and "order_date" in frame.columns else pd.Timestamp.now()
    )
    work = frame[frame["customer"].notna()].copy()
    if work.empty:
        raise ValueError("No transactions with a valid customer identifier were found.")

    grouped = work.groupby("customer", sort=True, observed=True)
    features = pd.DataFrame(index=grouped.size().index)
    features.index.name = "customer"
    features["frequency"] = (
        grouped["order_id"].nunique() if caps.orders and "order_id" in work.columns else grouped.size()
    ).astype(float)
    features["monetary"] = grouped["sales"].sum(min_count=1).astype(float).fillna(0.0)
    positive = grouped["sales"].apply(lambda values: float(values.clip(lower=0).sum()))
    negative = grouped["sales"].apply(lambda values: float((-values.clip(upper=0)).sum()))
    features["return_rate"] = (negative / positive.replace(0, np.nan)).fillna(0.0)
    features["aov"] = (features["monetary"] / features["frequency"].replace(0, np.nan)).fillna(0.0)
    features["lines"] = grouped.size().astype(float)

    if caps.quantity and "quantity" in work.columns:
        features["total_quantity"] = grouped["quantity"].sum(min_count=1).fillna(0.0).astype(float)
        features["avg_unit_price"] = grouped["unit_price"].mean().fillna(0.0).astype(float) if "unit_price" in work.columns else np.nan
    if caps.discount and "discount" in work.columns:
        features["avg_discount"] = grouped["discount"].mean().fillna(0.0).astype(float)
    if caps.unit_price and "unit_price" in work.columns and "avg_unit_price" not in features.columns:
        features["avg_unit_price"] = grouped["unit_price"].mean().fillna(0.0).astype(float)
    if caps.product and "product" in work.columns:
        features["product_variety"] = grouped["product"].nunique().astype(float)
    if caps.category and "category" in work.columns:
        features["category_variety"] = grouped["category"].nunique().astype(float)
    if caps.profit and "profit" in work.columns:
        features["profit_total"] = grouped["profit"].sum(min_count=1).fillna(0.0).astype(float)

    if caps.dates and "order_date" in work.columns:
        first = grouped["order_date"].min()
        last = grouped["order_date"].max()
        features["recency_days"] = ((ref - last).dt.total_seconds() / 86400).clip(lower=0).astype(float)
        features["lifetime_days"] = ((last - first).dt.total_seconds() / 86400).clip(lower=0).astype(float)

        monthly = (
            work.assign(_month=work["order_date"].dt.to_period("M"))
            .groupby(["customer", "_month"], observed=True)["order_id"].nunique()
            if caps.orders and "order_id" in work.columns
            else work.assign(_month=work["order_date"].dt.to_period("M"))
            .groupby(["customer", "_month"], observed=True).size()
        )
        month_counts = monthly.groupby(level=0)
        features["active_months"] = month_counts.size().astype(float)
        features["orders_per_active_month"] = (features["frequency"] / features["active_months"].replace(0, np.nan)).fillna(0.0)
        means = month_counts.mean().replace(0, np.nan)
        stds = month_counts.std(ddof=0).fillna(0.0)
        cv = (stds / means).fillna(0.0)
        features["purchase_consistency"] = (1.0 / (1.0 + cv)).astype(float)

    features = features.replace([np.inf, -np.inf], np.nan).fillna(0.0)
    features = features[[spec.name for spec in FEATURE_SPECS if spec.name in features.columns]]

    metadata = {
        "reference_date": ref.isoformat(),
        "reference_date_source": "explicit" if reference_date is not None else "max transaction date",
        "customers": int(len(features)),
        "transactions": int(len(work)),
        "date_min": work["order_date"].min().isoformat() if caps.dates and "order_date" in work.columns else None,
        "date_max": work["order_date"].max().isoformat() if caps.dates and "order_date" in work.columns else None,
        "feature_definitions": [
            {"name": spec.name, "label": spec.label, "description": spec.description}
            for spec in FEATURE_SPECS if spec.name in features.columns
        ],
    }
    return features, metadata


def feature_descriptions(names: list[str]) -> list[dict[str, str]]:
    return [
        {"name": name, "label": FEATURE_MAP[name].label, "description": FEATURE_MAP[name].description}
        for name in names if name in FEATURE_MAP
    ]
