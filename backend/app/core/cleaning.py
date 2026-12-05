"""Type coercion, validation, cleaning and capability detection.

The cleaning layer is deliberately explicit: every coercion and every dropped
row is counted so the interface can explain exactly what happened to a file.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from .config import FIELD_BY_KEY
from .data_loader import ColumnMappingError, validate_mapping


class CleaningError(Exception):
    """Raised when a dataset cannot produce a usable analytical table."""


@dataclass(frozen=True)
class Capabilities:
    """Analyses that are supported by the cleaned dataset."""

    revenue: bool
    profit: bool
    orders: bool
    quantity: bool
    unit_price: bool
    discount: bool
    dates: bool
    product: bool
    category: bool
    region: bool
    customer: bool
    derived_revenue: bool = False

    @property
    def has_any_breakdown(self) -> bool:
        return any((self.product, self.category, self.region, self.customer))

    @property
    def has_any_profitability(self) -> bool:
        return self.profit


@dataclass
class CleaningReport:
    rows_in: int = 0
    rows_out: int = 0
    duplicate_rows_found: int = 0
    duplicate_rows_removed: int = 0
    rows_missing_revenue: int = 0
    invalid_dates: int = 0
    missing_dates: int = 0
    date_coverage: float = 0.0
    order_coverage: float = 0.0
    profit_coverage: float = 0.0
    quantity_coverage: float = 0.0
    customer_coverage: float = 0.0
    product_coverage: float = 0.0
    discount_coverage: float = 0.0
    discount_scaled: bool = False
    invalid_discounts: int = 0
    negative_quantity_rows: int = 0
    negative_sales_rows: int = 0
    negative_profit_rows: int = 0
    revenue_derived: bool = False
    date_format_used: str = "Not available"
    invalid_numeric_fields: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


@dataclass
class CleanedDataset:
    data: pd.DataFrame
    capabilities: Capabilities
    report: CleaningReport
    mapping: dict[str, str | None]
    source_columns: list[str]
    revenue_basis: str
    date_min: pd.Timestamp | None
    date_max: pd.Timestamp | None


_CURRENCY_PATTERN = re.compile(r"[$€£¥₹]")
_CURRENCY_CODE_PATTERN = re.compile(r"\b(?:USD|EUR|GBP|INR|JPY|AUD|CAD|AED|SGD)\b", re.IGNORECASE)
_EMPTY_STRINGS = {"", "na", "n/a", "null", "none", "nan", "-", "--"}


def _clean_text_series(series: pd.Series) -> pd.Series:
    values = series.astype("string").str.strip()
    values = values.str.replace(r"\s+", " ", regex=True)
    values = values.mask(values.str.lower().isin(_EMPTY_STRINGS))
    return values


def _to_numeric(series: pd.Series) -> pd.Series:
    """Parse currency-like text into numbers without silently guessing units."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")

    values = _clean_text_series(series)
    had_percent = values.str.contains("%", na=False)
    negatives_in_parentheses = values.str.match(r"^\(.*\)$", na=False)
    values = values.str.replace(r"^\((.*)\)$", r"\1", regex=True)
    values = values.str.replace("%", "", regex=False)
    values = values.str.replace(_CURRENCY_PATTERN, "", regex=True)
    values = values.str.replace(_CURRENCY_CODE_PATTERN, "", regex=True)
    values = values.str.replace(",", "", regex=False)
    values = values.str.replace("\u00a0", "", regex=False)
    values = values.str.strip()
    parsed = pd.to_numeric(values, errors="coerce")
    parsed = parsed.mask(negatives_in_parentheses, -parsed)
    # Percent-signed values in a non-discount field are ambiguous; treating
    # "12%" as 12 is safer than silently converting it to 0.12.
    _ = had_percent
    return parsed


def _clean_identifier(series: pd.Series) -> pd.Series:
    values = _clean_text_series(series)
    values = values.str.replace(r"^(\d+)\.0$", r"\1", regex=True)
    return values


def _detect_dayfirst(values: pd.Series) -> tuple[bool, bool]:
    """Return (use_dayfirst, saw_ambiguity) from unambiguous D/M/Y evidence."""
    sample = values.dropna().astype(str).head(8_000)
    dayfirst_votes = 0
    monthfirst_votes = 0
    ambiguous = 0
    for text in sample:
        match = re.match(r"^\s*(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})", text)
        if not match:
            continue
        first, second = int(match.group(1)), int(match.group(2))
        if first > 12 and second <= 12:
            dayfirst_votes += 1
        elif second > 12 and first <= 12:
            monthfirst_votes += 1
        else:
            ambiguous += 1
    use_dayfirst = dayfirst_votes > monthfirst_votes and dayfirst_votes > 0
    return use_dayfirst, bool(ambiguous or dayfirst_votes or monthfirst_votes)


def _parse_dates(series: pd.Series, mode: str) -> tuple[pd.Series, str]:
    """Parse dates from text or native datetime values.

    ``mode`` is one of ``auto``, ``mdy`` or ``dmy``. Auto mode uses
    unambiguous values in the file to choose between day-first and
    month-first parsing, then falls back to month-first.
    """
    values = _clean_text_series(series)
    result = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")

    numeric = pd.to_numeric(values, errors="coerce")
    looks_like_serial = values.str.fullmatch(r"\d{5}(?:\.0+)?", na=False)
    serial_mask = looks_like_serial & numeric.between(20_000, 80_000)
    if serial_mask.any():
        serials = pd.to_datetime(
            numeric[serial_mask], unit="D", origin="1899-12-30", errors="coerce"
        )
        result.loc[serial_mask] = serials

    yyyymmdd_mask = values.str.fullmatch(r"(?:19|20)\d{6}", na=False) & ~serial_mask
    if yyyymmdd_mask.any():
        parsed_compact = pd.to_datetime(values[yyyymmdd_mask], format="%Y%m%d", errors="coerce")
        result.loc[yyyymmdd_mask] = parsed_compact

    remaining_mask = values.notna() & ~serial_mask & ~yyyymmdd_mask
    if remaining_mask.any():
        remaining = values[remaining_mask]
        if mode == "dmy":
            dayfirst = True
            mode_label = "Day-first (selected)"
        elif mode == "mdy":
            dayfirst = False
            mode_label = "Month-first (selected)"
        else:
            dayfirst, saw_ambiguous = _detect_dayfirst(remaining)
            mode_label = "Day-first (auto)" if dayfirst else "Month-first (auto)"
            if saw_ambiguous and not dayfirst:
                mode_label += " — ambiguous dates default to month-first"

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            try:
                parsed = pd.to_datetime(
                    remaining, errors="coerce", format="mixed", dayfirst=dayfirst
                )
            except (ValueError, TypeError):
                parsed = pd.to_datetime(remaining, errors="coerce", dayfirst=dayfirst)
        if getattr(parsed.dt, "tz", None) is not None:
            parsed = parsed.dt.tz_localize(None)
        result.loc[remaining_mask] = parsed
    else:
        mode_label = "Date values were already typed"

    return result, mode_label


def _normalise_discount(series: pd.Series) -> tuple[pd.Series, bool, int]:
    """Normalise discount values to 0..1 fractions.

    A column whose values are mostly above 1 is interpreted as percentage
    points. Values outside 0..100 are treated as invalid rather than clipped.
    """
    raw = _to_numeric(series)
    non_null = raw.dropna()
    if non_null.empty:
        return pd.Series(np.nan, index=series.index, dtype="float64"), False, 0

    max_value = float(non_null.max())
    scaled = False
    if max_value <= 1.5:
        fraction = raw.astype("float64")
    elif max_value <= 100:
        fraction = raw.astype("float64") / 100.0
        scaled = True
    else:
        fraction = raw.astype("float64") / 100.0
        scaled = True

    invalid_mask = raw.notna() & ((fraction < 0) | (fraction > 1))
    invalid_count = int(invalid_mask.sum())
    fraction = fraction.mask(invalid_mask)
    # Discounts above 100% (or negative discounts) are data errors.
    if max_value > 100:
        fraction = fraction.mask(raw > 100)
    return fraction.astype("float64"), scaled, invalid_count


def _coverage(series: pd.Series, rows: int) -> float:
    if rows == 0:
        return 0.0
    return float(series.notna().sum()) / rows


def clean_dataset(
    mapped: pd.DataFrame,
    mapping: dict[str, str | None],
    *,
    remove_duplicates: bool = True,
    date_format: str = "auto",
) -> CleanedDataset:
    """Clean a mapped dataset and determine which analyses are reliable.

    Coverage thresholds prevent totals that are materially incomplete from
    being presented as fact:
      * order counts require 90% order-ID coverage
      * units sold require 90% quantity coverage
      * profit and date analysis require 80% coverage
      * product/customer breakdowns require 50% coverage
    """
    validation = validate_mapping(mapping, list(mapping.values()) if mapping else None)
    # validate_mapping checks against mapped canonical names; validate the
    # original source mapping separately here using the available canonical keys.
    if not validation.is_valid:
        # The only meaningful source-level error here is duplicate mapping;
        # source existence is guaranteed by apply_column_mapping.
        source_errors = [error for error in validation.errors if "more than once" in error]
        if source_errors:
            raise ColumnMappingError(" ".join(source_errors))

    report = CleaningReport(rows_in=len(mapped))
    frame = mapped.copy()

    for column in frame.columns:
        if frame[column].dtype == object or str(frame[column].dtype).startswith("string"):
            frame[column] = _clean_text_series(frame[column])

    if remove_duplicates:
        duplicate_mask = frame.duplicated(keep="first")
        report.duplicate_rows_found = int(duplicate_mask.sum())
        report.duplicate_rows_removed = int(duplicate_mask.sum())
        frame = frame.loc[~duplicate_mask].copy()
    else:
        report.duplicate_rows_found = int(frame.duplicated(keep="first").sum())

    if frame.empty:
        raise CleaningError("No rows remain after removing duplicate records.")

    numeric_columns = [key for key in FIELD_BY_KEY if FIELD_BY_KEY[key].kind == "number"]
    for column in numeric_columns:
        if column not in frame.columns:
            continue
        original = frame[column]
        parsed = _to_numeric(original)
        invalid_count = int(original.notna().sum() - parsed.notna().sum())
        if invalid_count > 0:
            report.invalid_numeric_fields[FIELD_BY_KEY[column].label] = invalid_count
        frame[column] = parsed

    # ------------------------------------------------------------------
    # Revenue
    # ------------------------------------------------------------------
    revenue_derived = False
    if "sales" in frame.columns and frame["sales"].notna().any():
        revenue = frame["sales"].astype("float64")
        revenue_basis = "Sales column"
    elif "quantity" in frame.columns and "unit_price" in frame.columns:
        quantity = frame["quantity"].astype("float64")
        price = frame["unit_price"].astype("float64")
        if "discount" in frame.columns:
            discount_for_revenue = frame["discount"].fillna(0.0).clip(lower=0.0, upper=1.0)
        else:
            discount_for_revenue = 0.0
        revenue = (quantity * price * (1.0 - discount_for_revenue)).round(2)
        revenue_derived = True
        revenue_basis = "Derived from Quantity × Unit Price"
    else:
        raise CleaningError(
            "Revenue could not be calculated. Map a Sales column, or map both Quantity and Unit Price."
        )

    missing_revenue = revenue.isna()
    report.rows_missing_revenue = int(missing_revenue.sum())
    if missing_revenue.any():
        frame = frame.loc[~missing_revenue].copy()
        revenue = revenue.loc[~missing_revenue]
    if frame.empty:
        raise CleaningError("Every row has a missing or invalid revenue value.")
    frame["sales"] = revenue.astype("float64")
    report.revenue_derived = revenue_derived
    if revenue_derived:
        report.notes.append(
            "Revenue was derived from Quantity × Unit Price, less any valid discount, because no Sales column was mapped."
        )

    # ------------------------------------------------------------------
    # Identifiers and dimensions
    # ------------------------------------------------------------------
    for column in ("order_id", "customer"):
        if column in frame.columns:
            frame[column] = _clean_identifier(frame[column])

    for column in ("product", "category", "region"):
        if column in frame.columns:
            frame[column] = _clean_text_series(frame[column])

    for column in ("category", "region"):
        if column in frame.columns:
            frame[column] = frame[column].fillna("Unspecified")

    # ------------------------------------------------------------------
    # Dates
    # ------------------------------------------------------------------
    if "order_date" in frame.columns:
        raw_dates = frame["order_date"]
        parsed_dates, date_mode = _parse_dates(raw_dates, date_format)
        report.missing_dates = int(raw_dates.isna().sum())
        report.invalid_dates = int(raw_dates.notna().sum() - parsed_dates.notna().sum())
        report.date_coverage = _coverage(parsed_dates, len(frame))
        report.date_format_used = date_mode
        frame["order_date"] = parsed_dates
    else:
        report.date_coverage = 0.0

    # ------------------------------------------------------------------
    # Discounts
    # ------------------------------------------------------------------
    if "discount" in frame.columns:
        discount, scaled, invalid = _normalise_discount(frame["discount"])
        frame["discount"] = discount
        report.discount_scaled = scaled
        report.invalid_discounts = invalid
        report.discount_coverage = _coverage(discount, len(frame))
        if scaled and discount.notna().any():
            report.notes.append(
                "Discount values above 1 were interpreted as percentages and converted to fractions."
            )
        if invalid:
            report.notes.append(
                f"{invalid:,} discount value(s) fell outside 0–100% and were treated as missing."
            )

    # ------------------------------------------------------------------
    # Coverage and capabilities
    # ------------------------------------------------------------------
    rows = len(frame)
    report.rows_out = rows
    report.order_coverage = _coverage(frame["order_id"], rows) if "order_id" in frame.columns else 0.0
    report.profit_coverage = _coverage(frame["profit"], rows) if "profit" in frame.columns else 0.0
    report.quantity_coverage = _coverage(frame["quantity"], rows) if "quantity" in frame.columns else 0.0
    report.customer_coverage = _coverage(frame["customer"], rows) if "customer" in frame.columns else 0.0
    report.product_coverage = _coverage(frame["product"], rows) if "product" in frame.columns else 0.0
    if "discount" in frame.columns:
        report.discount_coverage = _coverage(frame["discount"], rows)

    has_dates = report.date_coverage >= 0.80
    has_profit = "profit" in frame.columns and report.profit_coverage >= 0.80
    has_orders = "order_id" in frame.columns and report.order_coverage >= 0.90
    has_quantity = "quantity" in frame.columns and report.quantity_coverage >= 0.90
    has_discount = (
        "discount" in frame.columns
        and report.discount_coverage >= 0.50
        and bool(frame["discount"].fillna(0).gt(0).any())
    )
    has_product = "product" in frame.columns and report.product_coverage >= 0.50
    has_customer = "customer" in frame.columns and report.customer_coverage >= 0.50
    has_category = (
        "category" in frame.columns
        and bool(frame["category"].notna().any())
        and bool((frame["category"] != "Unspecified").any())
    )
    has_region = (
        "region" in frame.columns
        and bool(frame["region"].notna().any())
        and bool((frame["region"] != "Unspecified").any())
    )

    if "profit" in frame.columns and not has_profit:
        report.notes.append(
            f"Profit was mapped but is present on only {report.profit_coverage:.0%} of rows. "
            "Profit metrics are hidden to avoid understating results."
        )
    if "order_id" in frame.columns and not has_orders:
        report.notes.append(
            f"Order ID is present on only {report.order_coverage:.0%} of rows. Order counts are disabled; line-item counts are shown instead."
        )
    if "quantity" in frame.columns and not has_quantity:
        report.notes.append(
            f"Quantity is present on only {report.quantity_coverage:.0%} of rows. Units sold is hidden to avoid understating volume."
        )
    if "order_date" in frame.columns and not has_dates:
        report.notes.append(
            f"Valid dates cover only {report.date_coverage:.0%} of rows. Trend, growth and date-filter analysis are disabled."
        )
    if "product" in frame.columns and not has_product:
        report.notes.append("Product data covers less than 50% of rows; product analysis is hidden.")
    if "customer" in frame.columns and not has_customer:
        report.notes.append("Customer data covers less than 50% of rows; customer analysis is hidden.")

    if not has_dates and report.invalid_dates:
        report.notes.append(
            f"{report.invalid_dates:,} non-empty date value(s) could not be parsed and are excluded from time analysis."
        )

    # ------------------------------------------------------------------
    # Derived date fields and anomaly flags
    # ------------------------------------------------------------------
    if has_dates:
        valid_dates = frame["order_date"].dropna()
        frame["Year"] = frame["order_date"].dt.year.astype("Int64")
        frame["Month"] = frame["order_date"].dt.strftime("%Y-%m")
        frame["Quarter"] = "Q" + frame["order_date"].dt.quarter.astype("Int64").astype("string")

    if "quantity" in frame.columns:
        report.negative_quantity_rows = int((frame["quantity"] < 0).sum())
    report.negative_sales_rows = int((frame["sales"] < 0).sum())
    if "profit" in frame.columns:
        report.negative_profit_rows = int((frame["profit"] < 0).sum())

    if report.negative_sales_rows:
        report.notes.append(
            f"{report.negative_sales_rows:,} line(s) have negative revenue; these are retained and included as returns."
        )
    if report.negative_quantity_rows:
        report.notes.append(
            f"{report.negative_quantity_rows:,} line(s) have negative quantity; these are retained as returns."
        )

    capabilities = Capabilities(
        revenue=True,
        profit=has_profit,
        orders=has_orders,
        quantity=has_quantity,
        unit_price="unit_price" in frame.columns and bool(frame["unit_price"].notna().any()),
        discount=has_discount,
        dates=has_dates,
        product=has_product,
        category=has_category,
        region=has_region,
        customer=has_customer,
        derived_revenue=revenue_derived,
    )

    preferred_columns = [
        "order_id",
        "order_date",
        "product",
        "category",
        "region",
        "customer",
        "quantity",
        "unit_price",
        "discount",
        "sales",
        "profit",
    ]
    output_columns = [column for column in preferred_columns if column in frame.columns]
    for column in ("Year", "Month", "Quarter"):
        if column in frame.columns:
            output_columns.append(column)
    frame = frame[output_columns].reset_index(drop=True)

    date_min = frame["order_date"].min() if "order_date" in frame.columns else None
    date_max = frame["order_date"].max() if "order_date" in frame.columns else None
    if pd.isna(date_min):
        date_min = None
    if pd.isna(date_max):
        date_max = None

    return CleanedDataset(
        data=frame,
        capabilities=capabilities,
        report=report,
        mapping=dict(mapping),
        source_columns=list(frame.columns),
        revenue_basis=revenue_basis,
        date_min=date_min,
        date_max=date_max,
    )
