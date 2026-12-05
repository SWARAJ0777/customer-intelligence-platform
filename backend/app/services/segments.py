"""Transparent, rule-based interpretation of unsupervised clusters.

Names are derived from measured cluster medians relative to the population.
The rules are returned with every profile so a user can see why a label was
chosen, and labels can be overridden without touching model assignments.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

RULES_V3 = [
    ("Champions", "low recency, frequent, high monetary"),
    ("Loyal Customers", "frequent, above-average monetary"),
    ("High-Value Customers", "high monetary, lower frequency"),
    ("Potential Loyalists", "recent, developing frequency"),
    ("New Customers", "recent, low frequency and short lifetime"),
    ("At-Risk Customers", "previously frequent, now inactive"),
    ("Price-Sensitive Customers", "high discount usage, lower average order value"),
    ("Occasional Customers", "low frequency, moderate recency"),
    ("Low-Engagement Customers", "inactive, low frequency, low monetary"),
]


def name_cluster(profile: dict[str, float], population: dict[str, pd.Series]) -> tuple[str, str]:
    """Return a business label plus the rule and measured values that justify it."""
    rec = profile.get("recency_days", np.nan)
    freq = profile.get("frequency", 0.0)
    mon = profile.get("monetary", 0.0)
    aov = profile.get("aov", 0.0)
    disc = profile.get("avg_discount", 0.0)
    life = profile.get("lifetime_days", 0.0)

    # Percentile of the cluster median within the population distribution.
    def pct(series: pd.Series, value: float) -> float:
        if series.empty or not np.isfinite(value):
            return 0.5
        return float((series <= value).mean())

    r_p = pct(population.get("recency_days", pd.Series(dtype=float)), rec)
    f_p = pct(population.get("frequency", pd.Series(dtype=float)), freq)
    m_p = pct(population.get("monetary", pd.Series(dtype=float)), mon)
    a_p = pct(population.get("aov", pd.Series(dtype=float)), aov)
    d_p = pct(population.get("avg_discount", pd.Series(dtype=float)), disc)

    evidence = (
        f"recency={rec:,.0f}d (p{r_p:.0%}), frequency={freq:,.1f} (p{f_p:.0%}), "
        f"monetary={mon:,.2f} (p{m_p:.0%}), AOV={aov:,.2f} (p{a_p:.0%}), "
        f"avg discount={disc:.1%} (p{d_p:.0%}), lifetime={life:,.0f}d"
    )

    if np.isfinite(rec) and r_p <= 0.35 and f_p >= 0.65 and m_p >= 0.65:
        return "Champions", f"Rule: recent (≤35th pct), frequent (≥65th), high monetary (≥65th). {evidence}"
    if f_p >= 0.65 and m_p >= 0.55 and r_p > 0.35:
        return "Loyal Customers", f"Rule: frequent (≥65th), above-median monetary (≥55th), moderately recent. {evidence}"
    if m_p >= 0.75 and f_p < 0.65:
        return "High-Value Customers", f"Rule: high monetary (≥75th) with lower frequency (<65th). {evidence}"
    if r_p <= 0.35 and f_p < 0.4 and life <= 180:
        return "New Customers", f"Rule: recent (≤35th), low frequency (<40th), short observed lifetime (≤180d). {evidence}"
    if r_p >= 0.7 and f_p >= 0.55:
        return "At-Risk Customers", f"Rule: inactive (≥70th recency percentile) but historically frequent (≥55th). {evidence}"
    if d_p >= 0.7 and a_p <= 0.4:
        return "Price-Sensitive Customers", f"Rule: high discount usage (≥70th) and low AOV (≤40th). {evidence}"
    if r_p <= 0.5 and f_p < 0.4 and life <= 365:
        return "Potential Loyalists", f"Rule: recent (≤50th), still infrequent (<40th), within first year. {evidence}"
    if r_p >= 0.6 and m_p <= 0.4 and f_p <= 0.4:
        return "Low-Engagement Customers", f"Rule: inactive (≥60th), low monetary and frequency (≤40th). {evidence}"
    return "Occasional Customers", f"Rule: no stronger pattern; moderate recency and frequency. {evidence}"


def build_profiles(
    features: pd.DataFrame,
    labels: np.ndarray,
    revenue_by_customer: pd.Series | None = None,
    profit_by_customer: pd.Series | None = None,
    custom_labels: dict[int, str] | None = None,
) -> list[dict[str, Any]]:
    """Profile each cluster using raw (unscaled) customer features."""
    total_revenue = float(features.get("monetary", pd.Series(dtype=float)).sum())
    population = {column: features[column] for column in features.columns}
    profiles: list[dict[str, Any]] = []
    for cluster in sorted(int(value) for value in np.unique(labels)):
        members = features.iloc[np.where(labels == cluster)[0]]
        size = int(len(members))
        medians = {name: float(value) for name, value in members.median(numeric_only=True).items()}
        means = {name: float(value) for name, value in members.mean(numeric_only=True).items()}
        revenue = float(members["monetary"].sum()) if "monetary" in members else 0.0
        name, reason = name_cluster(medians, population)
        profile = {
            "cluster_id": cluster,
            "label": (custom_labels or {}).get(cluster, name),
            "auto_label": name,
            "naming_rule": reason,
            "customised": cluster in (custom_labels or {}),
            "size": size,
            "share": size / max(1, len(features)),
            "revenue": revenue,
            "revenue_share": revenue / total_revenue if total_revenue else 0.0,
            "medians": medians,
            "means": means,
            "avg_frequency": means.get("frequency", 0.0),
            "avg_monetary": means.get("monetary", 0.0),
            "avg_recency": means.get("recency_days", 0.0),
            "avg_aov": means.get("aov", 0.0),
            "avg_order_value": means.get("aov", 0.0),
            "profit": float(profit_by_customer.reindex(members.index).sum()) if profit_by_customer is not None else None,
        }
        profiles.append(profile)
    return profiles
