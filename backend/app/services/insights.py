"""Transparent, rule-based business insight generation.

Each recommendation carries the measured evidence that triggered it. No
external generative service is required and no causal claim is made.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from . import analytics
from .utils import jsonable


def _money(value: float, symbol: str) -> str:
    if abs(value) >= 1_000_000:
        return f"{symbol}{value / 1_000_000:,.2f}M"
    if abs(value) >= 1_000:
        return f"{symbol}{value / 1_000:,.1f}K"
    return f"{symbol}{value:,.2f}"


def generate_insights(db: Session, filters: dict[str, Any]) -> dict[str, Any]:
    result = analytics.dashboard(db, filters)
    if result.get("empty"):
        return {"empty": True, "message": result["message"], "insights": []}
    frame, customers, _, context = analytics.apply_filters(db, filters)
    caps = context["caps"]
    kpis = result["kpis"]
    symbol = str(kpis.get("currency", "$"))
    insights: list[dict[str, Any]] = []

    def add(key: str, title: str, evidence: str, recommendation: str, severity: str = "info") -> None:
        insights.append({
            "key": key, "title": title, "evidence": evidence,
            "recommendation": recommendation, "severity": severity,
        })

    segments = result["charts"].get("segment_distribution", [])
    if segments:
        leader = segments[0]
        add(
            "top_segment",
            f"{leader['segment']} is the highest-value segment",
            f"{leader['customers']:,} customers ({leader['customers'] / max(1, kpis['total_customers']):.1%}) "
            f"generated {_money(leader['revenue'], symbol)}, "
            f"{leader['revenue_share']:.1%} of filtered revenue.",
            "Protect this segment first: reserve stock, prioritise service and test loyalty benefits before broad discounting.",
            "positive" if leader["revenue_share"] < 0.4 else "warning",
        )
        if leader["revenue_share"] >= 0.4:
            add(
                "concentration",
                "Revenue is concentrated in a single segment",
                f"The leading segment accounts for {leader['revenue_share']:.1%} of revenue.",
                "Diversify by developing a second segment; concentration raises the impact of any demand shock in the lead group.",
                "warning",
            )

    if "segment" in customers.columns:
        for segment, group in customers.groupby("segment", dropna=False):
            name = str(segment)
            avg_rec = float(group.get("recency_days", pd.Series([0])).mean())
            avg_freq = float(group.get("frequency", pd.Series([0])).mean())
            avg_aov = float(group.get("aov", pd.Series([0])).mean())
            if "At-Risk" in name:
                add(
                    f"atrisk_{segment}", f"Re-engagement opportunity: {name}",
                    f"{len(group):,} customers, mean recency {avg_rec:,.0f} days, mean frequency {avg_freq:,.1f} orders.",
                    "Run a reactivation test on a holdout group and measure incremental repeat purchases before scaling spend.",
                    "warning",
                )
            if "High-Value" in name or "Champions" in name:
                add(
                    f"loyalty_{segment}", f"Loyalty investment fits {name}",
                    f"{len(group):,} customers with mean AOV {_money(avg_aov, symbol)} across {avg_freq:,.1f} orders.",
                    "Offer early access or tiered rewards; avoid broad price discounts that erode margin on already loyal buyers.",
                    "positive",
                )
            if "Low-Engagement" in name or "Occasional" in name:
                add(
                    f"lowengagement_{segment}", f"Low-cost treatment for {name}",
                    f"{len(group):,} customers, mean recency {avg_rec:,.0f} days, mean frequency {avg_freq:,.1f} orders.",
                    "Cap acquisition spend for this group and test a single low-cost reminder before deeper investment.",
                    "neutral",
                )
            if "New" in name or "Potential Loyalist" in name:
                add(
                    f"onboarding_{segment}", f"Second-purchase campaign for {name}",
                    f"{len(group):,} recent customers with mean frequency {avg_freq:,.1f} orders.",
                    "Use onboarding content and a relevant bundle to encourage the next purchase, then measure repeat rate.",
                    "positive",
                )

    trend = result["charts"].get("revenue_trend", [])
    complete = [row for row in trend if not row.get("Is Partial") and row.get("Revenue") is not None]
    if len(complete) >= 6:
        first_half = float(np.mean([row["Revenue"] for row in complete[: len(complete) // 2]]))
        second_half = float(np.mean([row["Revenue"] for row in complete[len(complete) // 2:]]))
        if first_half > 0:
            change = (second_half - first_half) / first_half
            if abs(change) >= 0.05:
                direction = "declined" if change < 0 else "increased"
                add(
                    "activity_trend", f"Monthly revenue has {direction}",
                    f"Average complete-month revenue moved from {_money(first_half, symbol)} to "
                    f"{_money(second_half, symbol)} ({change:+.1%}) across {len(complete)} complete months.",
                    "Inspect product mix, category performance and segment activity in the weaker period before attributing the change to a cause.",
                    "warning" if change < 0 else "positive",
                )

    repeat_rate = kpis.get("repeat_customer_rate")
    if repeat_rate is not None:
        add(
            "retention", "Repeat-purchase base",
            f"{repeat_rate:.1%} of filtered customers purchased more than once.",
            "If repeat rate is low, prioritise post-purchase follow-up and measure changes against a holdout group.",
            "positive" if repeat_rate >= 0.5 else "warning",
        )

    if caps.category and result["charts"].get("category_revenue"):
        category = result["charts"]["category_revenue"][0]
        add(
            "category_leader", f"{category['name']} leads category revenue",
            f"{_money(category['revenue'], symbol)} ({category['share']:.1%} of filtered revenue).",
            "Check stock availability and margin in this category before shifting promotional budget away from it.",
            "info",
        )

    return {"empty": False, "insights": insights[:12], "basis": "Rule-based analysis of current filters; descriptive, not causal."}
