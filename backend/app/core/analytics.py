"""Business analytics: KPIs, aggregations, period comparisons and insights.

All functions are pure and operate on the cleaned canonical DataFrame. This
keeps calculations independently testable and ensures the interface cannot
introduce hardcoded values.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

import numpy as np
import pandas as pd

from .cleaning import Capabilities
from .formatting import (
    format_currency,
    format_date,
    format_number,
    format_percent,
    format_units,
    period_label,
    relative_change,
    safe_ratio,
)


# ---------------------------------------------------------------------------
# Filtering
# ---------------------------------------------------------------------------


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
            # Keep sidebar filters usable for very large catalogues: offer the
            # highest-revenue 1,000 values, while tables and totals still use
            # the complete dataset.
            revenue_by_value = df.groupby(key, dropna=True)["sales"].sum().sort_values(ascending=False)
            values = list(revenue_by_value.head(1_000).index.astype(str))
        else:
            values = sorted(values.unique().tolist())
        options[key] = values
    return options


def apply_filters(
    df: pd.DataFrame,
    caps: Capabilities,
    *,
    date_start=None,
    date_end=None,
    categories: Sequence[str] | None = None,
    regions: Sequence[str] | None = None,
    products: Sequence[str] | None = None,
    customers: Sequence[str] | None = None,
) -> pd.DataFrame:
    """Apply all active filters consistently to a cleaned dataset."""
    filtered = df
    if caps.dates and date_start is not None and date_end is not None:
        start = pd.Timestamp(date_start).normalize()
        end = pd.Timestamp(date_end).normalize() + pd.Timedelta(days=1)
        filtered = filtered[
            filtered["order_date"].notna()
            & (filtered["order_date"] >= start)
            & (filtered["order_date"] < end)
        ]

    for column, selection in (
        ("category", categories),
        ("region", regions),
        ("product", products),
        ("customer", customers),
    ):
        if selection and column in filtered.columns:
            filtered = filtered[filtered[column].astype(str).isin(list(selection))]

    return filtered


def total_rows_excluded_by_date(df: pd.DataFrame, caps: Capabilities) -> int:
    """Rows without a usable date that the date filter cannot include."""
    if not caps.dates or "order_date" not in df.columns:
        return 0
    return int(df["order_date"].isna().sum())


# ---------------------------------------------------------------------------
# KPIs
# ---------------------------------------------------------------------------


def compute_kpis(df: pd.DataFrame, caps: Capabilities) -> dict:
    """Calculate all headline metrics from the supplied rows only."""
    revenue = float(df["sales"].sum()) if "sales" in df.columns and not df.empty else 0.0
    rows = int(len(df))
    profit = None
    profit_revenue = None
    margin = None
    if caps.profit and "profit" in df.columns:
        profit_mask = df["profit"].notna()
        profit = float(df.loc[profit_mask, "profit"].sum())
        profit_revenue = float(df.loc[profit_mask, "sales"].sum())
        margin = safe_ratio(profit, profit_revenue)

    orders = None
    average_order_value = None
    if caps.orders and "order_id" in df.columns:
        orders = int(df["order_id"].dropna().nunique())
        average_order_value = safe_ratio(revenue, orders)

    units = float(df["quantity"].sum()) if caps.quantity and "quantity" in df.columns else None

    average_discount = None
    discounted_share = None
    if caps.discount and "discount" in df.columns:
        valid_discount = df["discount"].dropna()
        if not valid_discount.empty:
            average_discount = float(valid_discount.mean())
            discounted_share = float((valid_discount > 0).mean())

    return {
        "revenue": revenue,
        "profit": profit,
        "profit_revenue": profit_revenue,
        "margin": margin,
        "orders": orders,
        "line_items": rows,
        "units": units,
        "average_order_value": average_order_value,
        "average_discount": average_discount,
        "discounted_share": discounted_share,
        "rows": rows,
        "has_returns": bool((df.get("sales", pd.Series(dtype=float)) < 0).any())
        if "sales" in df.columns
        else False,
    }


def period_deltas(
    current: dict,
    previous: dict,
) -> dict[str, float | None]:
    """Relative changes between two KPI dictionaries."""
    return {
        "revenue": relative_change(current.get("revenue"), previous.get("revenue")),
        "profit": relative_change(current.get("profit"), previous.get("profit")),
        "orders": relative_change(current.get("orders"), previous.get("orders")),
        "units": relative_change(current.get("units"), previous.get("units")),
        "average_order_value": relative_change(
            current.get("average_order_value"), previous.get("average_order_value")
        ),
        "margin": (
            current["margin"] - previous["margin"]
            if current.get("margin") is not None and previous.get("margin") is not None
            else None
        ),
    }


def comparison_kpis(
    df: pd.DataFrame,
    caps: Capabilities,
    *,
    date_start,
    date_end,
    categories: Sequence[str] | None = None,
    regions: Sequence[str] | None = None,
    products: Sequence[str] | None = None,
    customers: Sequence[str] | None = None,
) -> tuple[dict | None, dict]:
    """Current KPIs plus the previous equal-length window (all other filters held)."""
    non_date = apply_filters(
        df,
        caps,
        categories=categories,
        regions=regions,
        products=products,
        customers=customers,
    )
    start = pd.Timestamp(date_start).normalize()
    end = pd.Timestamp(date_end).normalize()
    window_days = max(1, (end - start).days + 1)
    previous_end = start - pd.Timedelta(days=1)
    previous_start = previous_end - pd.Timedelta(days=window_days - 1)

    previous_rows = non_date[
        non_date["order_date"].notna()
        & (non_date["order_date"] >= previous_start)
        & (non_date["order_date"] < start)
    ]
    if previous_rows.empty:
        return None, {}
    return compute_kpis(previous_rows, caps), {
        "start": previous_start,
        "end": previous_end,
    }


# ---------------------------------------------------------------------------
# Time series and growth
# ---------------------------------------------------------------------------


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


def _profit_revenue_by(
    working: pd.DataFrame, dimension: str
) -> pd.Series:
    """Revenue from rows with a valid profit value, grouped by a dimension.

    This is the correct denominator for a profit margin when profit coverage
    is partial; it avoids mixing profit from some rows with revenue from all.
    """
    with_profit_revenue = working.assign(
        _profit_revenue=working["sales"].where(working["profit"].notna())
    )
    return with_profit_revenue.groupby(dimension, observed=True)["_profit_revenue"].sum(
        min_count=1
    )


def time_series(df: pd.DataFrame, caps: Capabilities, granularity: str = "M") -> pd.DataFrame:
    """Aggregate revenue/profit/orders by day, month or year.

    Missing periods are not fabricated as zero. The final period is flagged
    when the data ends before the calendar period ends, so growth comparisons
    can exclude a partial month.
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
        # Margin must use revenue from rows where profit exists.
        profit_revenue = grouped.apply(
            lambda group: group.loc[group["profit"].notna(), "sales"].sum(),
            include_groups=False,
        )
        result["_Profit Revenue"] = profit_revenue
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


@dataclass
class GrowthSummary:
    latest_period: str | None
    latest_revenue: float | None
    previous_period: str | None
    previous_revenue: float | None
    change: float | None
    peak_period: str | None
    peak_revenue: float | None
    complete_periods: int
    partial_latest: bool


def growth_series(time_df: pd.DataFrame) -> pd.DataFrame:
    """Add period-over-period revenue growth, excluding a partial final period."""
    if time_df.empty:
        return time_df.assign(Growth=pd.Series(dtype=float))
    complete = time_df[~time_df["Is Partial"]].copy()
    complete["Growth"] = complete["Revenue"].pct_change(fill_method=None)
    return complete


def growth_summary(time_df: pd.DataFrame) -> GrowthSummary:
    """Latest complete-period growth plus the strongest complete period."""
    if time_df.empty:
        return GrowthSummary(None, None, None, None, None, None, None, 0, False)
    complete = time_df[~time_df["Is Partial"]].copy()
    partial_latest = bool(time_df["Is Partial"].iloc[-1])
    if complete.empty:
        return GrowthSummary(None, None, None, None, None, None, None, 0, partial_latest)

    peak_row = complete.loc[complete["Revenue"].idxmax()]
    latest = complete.iloc[-1]
    latest_period = str(latest["Period Label"])
    latest_revenue = float(latest["Revenue"])
    previous_period = None
    previous_revenue = None
    change = None
    if len(complete) >= 2:
        previous = complete.iloc[-2]
        previous_period = str(previous["Period Label"])
        previous_revenue = float(previous["Revenue"])
        change = relative_change(latest_revenue, previous_revenue)

    return GrowthSummary(
        latest_period=latest_period,
        latest_revenue=latest_revenue,
        previous_period=previous_period,
        previous_revenue=previous_revenue,
        change=change,
        peak_period=str(peak_row["Period Label"]),
        peak_revenue=float(peak_row["Revenue"]),
        complete_periods=len(complete),
        partial_latest=partial_latest,
    )


# ---------------------------------------------------------------------------
# Dimension aggregations
# ---------------------------------------------------------------------------


def dimension_summary(
    df: pd.DataFrame,
    caps: Capabilities,
    dimension: str,
    *,
    top_n: int | None = None,
    ascending: bool = False,
) -> pd.DataFrame:
    """Aggregate performance for product, category, region or customer."""
    if dimension not in df.columns or df.empty:
        return pd.DataFrame()
    working = df[df[dimension].notna()].copy()
    if working.empty:
        return pd.DataFrame()

    grouped = working.groupby(dimension, observed=True, dropna=True)
    result = pd.DataFrame({"Revenue": grouped["sales"].sum(min_count=1), "Rows": grouped.size()})
    if caps.profit:
        result["Profit"] = grouped["profit"].sum(min_count=1)
        result["_Profit Revenue"] = grouped.apply(
            lambda group: group.loc[group["profit"].notna(), "sales"].sum(),
            include_groups=False,
        )
        result["Margin"] = result.apply(
            lambda row: safe_ratio(row["Profit"], row["_Profit Revenue"]), axis=1
        )
    else:
        result["Profit"] = np.nan
        result["Margin"] = np.nan
    if caps.orders:
        result["Orders"] = grouped["order_id"].nunique()
        result["Average Order Value"] = result.apply(
            lambda row: safe_ratio(row["Revenue"], row["Orders"]), axis=1
        )
    else:
        result["Orders"] = np.nan
        result["Average Order Value"] = np.nan
    if caps.quantity:
        result["Units"] = grouped["quantity"].sum(min_count=1)
    else:
        result["Units"] = np.nan

    result = result.reset_index().rename(columns={dimension: dimension.title()})
    total_revenue = float(result["Revenue"].sum())
    result["Share"] = result["Revenue"].map(
        lambda value: safe_ratio(value, total_revenue) if total_revenue else None
    )
    result = result.sort_values("Revenue", ascending=ascending).reset_index(drop=True)
    result["Rank"] = np.arange(1, len(result) + 1)
    if top_n is not None:
        result = result.head(top_n).copy()
    result = result.drop(columns=["_Profit Revenue"], errors="ignore")
    return result


def product_performance(df: pd.DataFrame, caps: Capabilities) -> pd.DataFrame:
    return dimension_summary(df, caps, "product")


def category_performance(df: pd.DataFrame, caps: Capabilities) -> pd.DataFrame:
    return dimension_summary(df, caps, "category")


def region_performance(df: pd.DataFrame, caps: Capabilities) -> pd.DataFrame:
    return dimension_summary(df, caps, "region")


def customer_performance(df: pd.DataFrame, caps: Capabilities) -> pd.DataFrame:
    return dimension_summary(df, caps, "customer")


def lowest_products(df: pd.DataFrame, caps: Capabilities, n: int = 10) -> pd.DataFrame:
    products = product_performance(df, caps)
    if products.empty:
        return products
    return products.sort_values("Revenue", ascending=True).head(n).reset_index(drop=True)


def customer_concentration(customer_df: pd.DataFrame) -> pd.DataFrame:
    if customer_df.empty:
        return pd.DataFrame(columns=["Rank", "Customer", "Revenue", "Cumulative Share"])
    result = customer_df.sort_values("Revenue", ascending=False).reset_index(drop=True)
    total = float(result["Revenue"].sum())
    result["Cumulative Share"] = (
        result["Revenue"].cumsum() / total if total else np.nan
    )
    result["Revenue Share"] = result["Revenue"].map(lambda value: safe_ratio(value, total))
    return result


def profit_distribution(df: pd.DataFrame, caps: Capabilities) -> pd.Series:
    """Profit values per order (preferred) or per line item."""
    if not caps.profit or "profit" not in df.columns or df.empty:
        return pd.Series(dtype=float)
    if caps.orders and "order_id" in df.columns:
        values = df.dropna(subset=["profit"]).groupby("order_id")["profit"].sum()
    else:
        values = df["profit"].dropna()
    return values.astype(float)


def order_value_distribution(df: pd.DataFrame, caps: Capabilities) -> pd.Series:
    if not caps.orders or "order_id" not in df.columns or df.empty:
        return pd.Series(dtype=float)
    return df.groupby("order_id")["sales"].sum().astype(float)


def discount_analysis(df: pd.DataFrame, caps: Capabilities) -> pd.DataFrame:
    """Revenue, margin and order profile by discount band."""
    if not caps.discount or "discount" not in df.columns or df.empty:
        return pd.DataFrame()
    working = df[df["discount"].notna()].copy()
    if working.empty:
        return pd.DataFrame()

    bins = [-0.000001, 0.000001, 0.10, 0.20, 1.000001]
    labels = ["No discount", "1–10%", "10–20%", "20%+"]
    working["Discount Band"] = pd.cut(
        working["discount"], bins=bins, labels=labels, include_lowest=True, right=False
    )
    grouped = working.groupby("Discount Band", observed=True)
    result = pd.DataFrame(
        {
            "Revenue": grouped["sales"].sum(min_count=1),
            "Rows": grouped.size(),
            "Average Discount": grouped["discount"].mean(),
        }
    )
    if caps.profit:
        result["Profit"] = grouped["profit"].sum(min_count=1)
        result["_Profit Revenue"] = grouped.apply(
            lambda group: group.loc[group["profit"].notna(), "sales"].sum(),
            include_groups=False,
        )
        result["Margin"] = result.apply(
            lambda row: safe_ratio(row["Profit"], row["_Profit Revenue"]), axis=1
        )
    else:
        result["Profit"] = np.nan
        result["Margin"] = np.nan
    if caps.orders:
        result["Orders"] = grouped["order_id"].nunique()
    else:
        result["Orders"] = np.nan
    if caps.quantity:
        result["Units"] = grouped["quantity"].sum(min_count=1)
    else:
        result["Units"] = np.nan

    result = result.reset_index()
    total_revenue = float(result["Revenue"].sum())
    result["Revenue Share"] = result["Revenue"].map(
        lambda value: safe_ratio(value, total_revenue) if total_revenue else None
    )
    result = result.drop(columns=["_Profit Revenue"], errors="ignore")
    return result


# ---------------------------------------------------------------------------
# Insights
# ---------------------------------------------------------------------------


@dataclass
class Insight:
    key: str
    title: str
    body: str
    recommendation: str
    tone: str = "neutral"
    icon: str = "info"


def _top_loss_products(products: pd.DataFrame, n: int = 3) -> pd.DataFrame:
    if products.empty or "Profit" not in products.columns:
        return pd.DataFrame()
    return products[products["Profit"] < 0].sort_values("Profit").head(n)


def build_insights(
    df: pd.DataFrame,
    caps: Capabilities,
    *,
    kpis: dict | None = None,
    categories: pd.DataFrame | None = None,
    regions: pd.DataFrame | None = None,
    products: pd.DataFrame | None = None,
    customers: pd.DataFrame | None = None,
    discounts: pd.DataFrame | None = None,
    time_df: pd.DataFrame | None = None,
) -> list[Insight]:
    """Generate only conclusions that are directly supported by the data."""
    if df.empty:
        return []

    kpis = kpis or compute_kpis(df, caps)
    categories = categories if categories is not None else category_performance(df, caps)
    regions = regions if regions is not None else region_performance(df, caps)
    products = products if products is not None else product_performance(df, caps)
    customers = customers if customers is not None else customer_performance(df, caps)
    discounts = discounts if discounts is not None else discount_analysis(df, caps)
    if time_df is None:
        time_df = time_series(df, caps, "M")

    insights: list[Insight] = []
    total_revenue = float(kpis.get("revenue") or 0)
    overall_margin = kpis.get("margin")
    currency = "$"  # replaced by the UI when rendered; amounts below use a neutral prefix

    # Growth of the latest complete month.
    growth = growth_summary(time_df)
    if growth.change is not None and growth.previous_period:
        direction = "increased" if growth.change >= 0 else "decreased"
        tone = "positive" if growth.change >= 0 else "warning"
        if abs(growth.change) < 0.02:
            tone = "neutral"
        recommendation = (
            "Identify the products and regions behind the increase and protect their availability."
            if growth.change >= 0
            else "Check discounting, product mix and regional performance before assuming the decline is seasonal."
        )
        partial_note = (
            " The current partial period is excluded from this comparison."
            if growth.partial_latest
            else ""
        )
        insights.append(
            Insight(
                key="growth",
                title="Latest complete month",
                body=(
                    f"Revenue was {format_currency(growth.latest_revenue, currency, compact=True)} in "
                    f"{growth.latest_period}, {direction} {format_percent(abs(growth.change))} from "
                    f"{growth.previous_period} ({format_currency(growth.previous_revenue, currency, compact=True)})."
                    f"{partial_note}"
                ),
                recommendation=recommendation,
                tone=tone,
                icon="trend",
            )
        )

    # Loss-making products.
    if caps.profit and not products.empty:
        loss_products = _top_loss_products(products, 3)
        if not loss_products.empty:
            loss_revenue = float(loss_products["Revenue"].sum())
            loss_share = safe_ratio(abs(loss_revenue), total_revenue) if total_revenue else None
            worst = loss_products.iloc[0]
            body = (
                f"{len(loss_products)} product(s) are loss-making. The largest loss is "
                f"{format_currency(worst['Profit'], currency, compact=True)} from {worst['Product']}."
            )
            if loss_share is not None:
                body += f" Together they represent {format_percent(loss_share)} of revenue."
            insights.append(
                Insight(
                    key="loss_products",
                    title="Loss-making products need attention",
                    body=body,
                    recommendation=(
                        "Review pricing, discount policy and return costs for these products; "
                        "a revenue-leading item can still destroy margin."
                    ),
                    tone="warning",
                    icon="alert",
                )
            )

    # Category leader.
    if caps.category and not categories.empty and total_revenue > 0:
        leader = categories.iloc[0]
        body = (
            f"{leader['Category']} generates {format_currency(leader['Revenue'], currency, compact=True)} "
            f"({format_percent(leader['Share'])} of revenue)."
        )
        if caps.profit and pd.notna(leader.get("Margin")):
            body += f" Its profit margin is {format_percent(leader['Margin'])}."
        recommendation = "Protect availability and margin in this category; it is the primary revenue engine."
        if caps.profit and overall_margin is not None and pd.notna(leader.get("Margin")):
            if leader["Margin"] < overall_margin:
                recommendation = (
                    "This category leads revenue but trails the company margin. Review its cost base and discounting."
                )
        insights.append(
            Insight(
                key="category_leader",
                title="Revenue is concentrated in one category",
                body=body,
                recommendation=recommendation,
                tone="positive",
                icon="layers",
            )
        )

    # Weakest profitable category.
    if caps.profit and len(categories) >= 2 and total_revenue > 0:
        material = categories[categories["Share"].fillna(0) >= 0.03].copy()
        material = material.dropna(subset=["Margin"])
        if len(material) >= 2:
            weakest = material.sort_values("Margin").iloc[0]
            if overall_margin is not None and weakest["Margin"] < overall_margin - 0.02:
                insights.append(
                    Insight(
                        key="weak_category",
                        title="A material category is below company margin",
                        body=(
                            f"{weakest['Category']} has a {format_percent(weakest['Margin'])} margin "
                            f"versus {format_percent(overall_margin)} overall, on "
                            f"{format_percent(weakest['Share'])} of revenue."
                        ),
                        recommendation=(
                            "Audit supplier costs and discount depth in this category before increasing promotional spend."
                        ),
                        tone="warning",
                        icon="margin",
                    )
                )

    # Region leader.
    if caps.region and not regions.empty and total_revenue > 0:
        leader = regions.iloc[0]
        body = (
            f"{leader['Region']} is the strongest region with "
            f"{format_currency(leader['Revenue'], currency, compact=True)} "
            f"({format_percent(leader['Share'])} of revenue)."
        )
        if caps.profit and pd.notna(leader.get("Margin")):
            body += f" Its margin is {format_percent(leader['Margin'])}."
        insights.append(
            Insight(
                key="region_leader",
                title="Regional performance is led by one market",
                body=body,
                recommendation=(
                    "Document the assortment and service model behind this region and test it in the next-best market."
                ),
                tone="positive",
                icon="map",
            )
        )

    # Product leader and unit-vs-revenue mismatch.
    if caps.product and not products.empty and total_revenue > 0:
        leader = products.iloc[0]
        body = (
            f"{leader['Product']} is the top product by revenue with "
            f"{format_currency(leader['Revenue'], currency, compact=True)} "
            f"({format_percent(leader['Share'])} of total)."
        )
        recommendation = "Maintain stock cover and monitor margin as volume grows."
        if caps.quantity:
            by_units = products.sort_values("Units", ascending=False).iloc[0]
            if str(by_units["Product"]) != str(leader["Product"]):
                body += (
                    f" The volume leader is different: {by_units['Product']} sold "
                    f"{format_units(by_units['Units'])} units."
                )
                recommendation = (
                    "Protect the revenue leader for profit and the volume leader for basket traffic; "
                    "they play different roles."
                )
        insights.append(
            Insight(
                key="product_leader",
                title="One product carries a meaningful revenue share",
                body=body,
                recommendation=recommendation,
                tone="neutral",
                icon="box",
            )
        )

    # Discount pressure.
    if caps.discount and not discounts.empty and caps.profit:
        high = discounts[discounts["Discount Band"] == "20%+"]
        none = discounts[discounts["Discount Band"] == "No discount"]
        if not high.empty and not none.empty:
            high_row, none_row = high.iloc[0], none.iloc[0]
            if (
                pd.notna(high_row.get("Margin"))
                and pd.notna(none_row.get("Margin"))
                and int(high_row["Rows"]) >= 10
                and int(none_row["Rows"]) >= 10
            ):
                gap = none_row["Margin"] - high_row["Margin"]
                if gap > 0.01:
                    insights.append(
                        Insight(
                            key="discount_pressure",
                            title="Deep discounts are associated with lower margin",
                            body=(
                                f"Rows discounted above 20% earn a {format_percent(high_row['Margin'])} margin, "
                                f"versus {format_percent(none_row['Margin'])} on undiscounted rows "
                                f"({format_percent(abs(gap))} difference)."
                            ),
                            recommendation=(
                                "Test shallower discount thresholds on the categories where deep discounts are concentrated."
                            ),
                            tone="warning",
                            icon="discount",
                        )
                    )

    # Customer concentration.
    if caps.customer and not customers.empty and total_revenue > 0:
        concentration = customer_concentration(customers)
        if len(concentration) >= 10:
            top_count = max(1, int(round(len(concentration) * 0.10)))
            top_share = float(concentration.head(top_count)["Revenue"].sum()) / total_revenue
            if top_share >= 0.30:
                insights.append(
                    Insight(
                        key="customer_concentration",
                        title="Revenue depends on a small customer group",
                        body=(
                            f"The top {top_count} customers ({top_count / len(concentration):.0%} of customers) "
                            f"account for {format_percent(top_share)} of revenue."
                        ),
                        recommendation=(
                            "Build retention plans for these accounts and reduce single-customer dependency risk."
                        ),
                        tone="warning",
                        icon="users",
                    )
                )

    # A neutral, factual fallback if the mapped data cannot support the
    # higher-level rules above.
    if not insights:
        profit_text = ""
        if kpis.get("profit") is not None:
            profit_text = (
                f" Profit is {format_currency(kpis['profit'], currency, compact=True)} "
                f"at a {format_percent(kpis['margin'])} margin."
            )
        insights.append(
            Insight(
                key="baseline",
                title="Revenue baseline established",
                body=(
                    f"The current selection contains {format_number(kpis['line_items'])} line items and "
                    f"{format_currency(kpis['revenue'], currency, compact=True)} in revenue.{profit_text}"
                ),
                recommendation=(
                    "Map product, category, region or customer columns to unlock comparative insights."
                    if not caps.has_any_breakdown
                    else "Add a profit column to evaluate margin, not just revenue."
                ),
                tone="neutral",
                icon="info",
            )
        )

    return insights[:8]


def filters_description(
    *,
    date_start=None,
    date_end=None,
    categories: Sequence[str] | None = None,
    regions: Sequence[str] | None = None,
    products: Sequence[str] | None = None,
    customers: Sequence[str] | None = None,
) -> list[str]:
    lines: list[str] = []
    if date_start is not None and date_end is not None:
        lines.append(f"Date: {format_date(date_start)} to {format_date(date_end)}")
    for label, values in (
        ("Category", categories),
        ("Region", regions),
        ("Product", products),
        ("Customer", customers),
    ):
        if values:
            preview = ", ".join(str(value) for value in list(values)[:4])
            if len(values) > 4:
                preview += f" +{len(values) - 4} more"
            lines.append(f"{label}: {preview}")
    return lines or ["All rows"]
