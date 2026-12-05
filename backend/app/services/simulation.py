"""Transparent what-if business scenarios (hypothetical, not forecasts)."""

from __future__ import annotations

from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from . import analytics
from .utils import jsonable


def simulate(db: Session, payload: dict[str, Any], filters: dict[str, Any] | None = None) -> dict[str, Any]:
    frame, customers, _, _ = analytics.apply_filters(db, filters or {})
    if customers.empty:
        return {"empty": True, "message": "No customers match the current filters."}

    frequency_uplift = float(payload.get("frequency_uplift", 0.0))
    aov_uplift = float(payload.get("aov_uplift", 0.0))
    retention_uplift = float(payload.get("retention_uplift", 0.0))
    budget = float(payload.get("budget", 0.0))
    for name, value in (("frequency_uplift", frequency_uplift), ("aov_uplift", aov_uplift),
                        ("retention_uplift", retention_uplift)):
        if value < -1 or value > 10 or not pd.notna(value):
            raise ValueError(f"'{name}' must be between -1 and 10.")
    # Budget is a monetary amount, not a rate; it is allocated across segments.
    if not pd.notna(budget) or budget < 0 or budget > 1_000_000_000_000:
        raise ValueError("'budget' must be a finite, non-negative amount.")

    allocation = {str(key): float(value) for key, value in (payload.get("allocation") or {}).items()}
    total_allocation = sum(max(0.0, value) for value in allocation.values())
    baseline = float(customers["monetary"].sum()) if "monetary" in customers else 0.0
    rows: list[dict[str, Any]] = []
    simulated_total = 0.0
    for segment, group in customers.groupby("segment", dropna=False):
        seg_base = float(group["monetary"].sum())
        seg_freq = float(group["frequency"].mean()) if "frequency" in group else 1.0
        seg_aov = float(group["aov"].mean()) if "aov" in group else 0.0
        retention_factor = 1.0 + retention_uplift * (0.5 if "At-Risk" in str(segment) or "Low-Engagement" in str(segment) else 1.0)
        scenario = seg_base * (1.0 + frequency_uplift * min(1.0, seg_freq / 5.0)) * (1.0 + aov_uplift) * max(0.0, retention_factor)
        simulated_total += scenario
        share = (max(0.0, allocation.get(str(segment), 0.0)) / total_allocation) if total_allocation else 0.0
        rows.append({
            "segment": str(segment),
            "customers": int(len(group)),
            "baseline_revenue": seg_base,
            "scenario_revenue": scenario,
            "incremental_revenue": scenario - seg_base,
            "avg_frequency": seg_freq,
            "avg_aov": seg_aov,
            "budget_allocation": budget * share,
            "assumed_budget_share": share,
        })
    rows.sort(key=lambda row: -row["incremental_revenue"])
    incremental = simulated_total - baseline
    return jsonable({
        "empty": False,
        "baseline_revenue": baseline,
        "scenario_revenue": simulated_total,
        "incremental_revenue": incremental,
        "incremental_percentage": incremental / baseline if baseline else 0.0,
        "budget": budget,
        "segments": rows,
        "assumptions": [
            "Frequency uplift is applied proportionally to each segment's observed frequency, capped at a 100% lift effect.",
            "AOV uplift is applied uniformly across segments.",
            "Retention uplift has half the effect for at-risk and low-engagement segments.",
            "Budget allocation is distributed by the percentages supplied by the user.",
            "No causal effect is assumed and no campaign response is estimated from the clustering.",
        ],
        "disclaimer": "HYPOTHETICAL SCENARIO. These are arithmetic projections under the stated assumptions, not forecasts or guaranteed outcomes.",
    })
