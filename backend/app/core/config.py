"""Application-wide constants and dataset field definitions.

Every analytical column the app understands is declared here exactly once.
The loader uses the aliases for automatic column detection, and the UI uses
the descriptions to render the mapping screen and data dictionary.
"""

from __future__ import annotations

from dataclasses import dataclass

MAX_FILE_SIZE_MB = 60
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
MAX_ROWS = 2_000_000
SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


@dataclass(frozen=True)
class FieldSpec:
    """A canonical analytical field and the source names it can come from."""

    key: str
    label: str
    kind: str
    aliases: tuple[str, ...]
    description: str
    group: str = "Dimension"


# Field order matters for automatic detection: earlier fields claim their
# source column first, which prevents ambiguous matches later.
FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec(
        key="order_id",
        label="Order ID",
        kind="identifier",
        aliases=(
            "order id",
            "orderid",
            "order number",
            "order no",
            "order code",
            "invoice no",
            "invoice number",
            "invoice",
            "transaction id",
            "transaction number",
            "receipt number",
        ),
        description="Unique identifier for an order. Multiple rows can share an order ID (one row per line item).",
        group="Identifiers",
    ),
    FieldSpec(
        key="order_date",
        label="Order Date",
        kind="date",
        aliases=(
            "order date",
            "date",
            "invoice date",
            "purchase date",
            "transaction date",
            "sales date",
            "order timestamp",
            "created at",
        ),
        description="Date of the transaction. Enables trends, period comparisons and the date filter.",
        group="Dimensions",
    ),
    FieldSpec(
        key="sales",
        label="Sales / Revenue",
        kind="number",
        aliases=(
            "sales",
            "revenue",
            "total sales",
            "sales amount",
            "net sales",
            "gross sales",
            "sales value",
            "amount",
            "total amount",
            "order total",
            "total price",
            "line total",
            "subtotal",
            "turnover",
            "item outlet sales",
        ),
        description="Net sales value for the line item. If absent, it is derived from quantity x unit price (less discount).",
        group="Measures",
    ),
    FieldSpec(
        key="quantity",
        label="Quantity",
        kind="number",
        aliases=(
            "quantity",
            "qty",
            "units",
            "units sold",
            "quantity sold",
            "quantity ordered",
            "item quantity",
            "order qty",
            "item qty",
            "volume",
        ),
        description="Units sold on the line item. Negative values are treated as returns.",
        group="Measures",
    ),
    FieldSpec(
        key="unit_price",
        label="Unit Price",
        kind="number",
        aliases=(
            "unit price",
            "unitprice",
            "price",
            "price per unit",
            "list price",
            "selling price",
            "retail price",
            "item mrp",
            "mrp",
            "rate",
        ),
        description="Price per unit. Used to derive revenue when a sales column is unavailable.",
        group="Measures",
    ),
    FieldSpec(
        key="profit",
        label="Profit",
        kind="number",
        aliases=(
            "profit",
            "gross profit",
            "net profit",
            "profit amount",
            "profit value",
            "earnings",
        ),
        description="Profit for the line item. Profit KPIs and margins are shown only when this field is mapped.",
        group="Measures",
    ),
    FieldSpec(
        key="discount",
        label="Discount",
        kind="number",
        aliases=(
            "discount",
            "discount rate",
            "discount percent",
            "discount percentage",
            "discount pct",
            "disc",
        ),
        description="Discount rate. Fractions (0.15) and percentages (15) are both detected and normalised.",
        group="Measures",
    ),
    FieldSpec(
        key="product",
        label="Product",
        kind="text",
        aliases=(
            "product",
            "product name",
            "item",
            "item name",
            "product title",
            "sku",
            "product description",
            "description",
        ),
        description="Product or SKU. Powers product performance and top/bottom product analysis.",
        group="Dimensions",
    ),
    FieldSpec(
        key="category",
        label="Category",
        kind="text",
        aliases=(
            "category",
            "product category",
            "category name",
            "department",
            "product type",
            "item type",
        ),
        description="Product category used for category revenue and profitability analysis.",
        group="Dimensions",
    ),
    FieldSpec(
        key="region",
        label="Region",
        kind="text",
        aliases=(
            "region",
            "sales region",
            "territory",
            "market",
            "area",
            "state",
            "province",
            "country",
            "location",
            "city",
            "zone",
            "outlet",
            "outlet identifier",
            "store",
            "branch",
        ),
        description="Sales region or geography used for regional performance analysis.",
        group="Dimensions",
    ),
    FieldSpec(
        key="customer",
        label="Customer",
        kind="text",
        aliases=(
            "customer id",
            "customer",
            "customer name",
            "client",
            "client id",
            "customer code",
            "buyer",
            "user id",
            "userid",
            "account id",
            "account",
            "member id",
            "shopper id",
        ),
        description="Customer identifier or name. Avoid uploading direct personal data such as email addresses.",
        group="Dimensions",
    ),
)

FIELD_BY_KEY = {field.key: field for field in FIELDS}
FIELD_LABELS = {field.key: field.label for field in FIELDS}
FIELD_KEYS = tuple(field.key for field in FIELDS)
