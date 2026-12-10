"""Safe dataset ingestion, column detection and mapping.

Uploaded files are only ever read with pandas. Nothing is executed, and the
app never evaluates formulas, macros or Python embedded in an upload.
"""

from __future__ import annotations

import codecs
import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .config import (
    FIELD_BY_KEY,
    FIELD_KEYS,
    FIELDS,
    MAX_FILE_SIZE_BYTES,
    MAX_FILE_SIZE_MB,
    MAX_ROWS,
    SUPPORTED_EXTENSIONS,
)


class DataLoadError(Exception):
    """Raised when an uploaded file cannot be safely read as tabular data."""


class ColumnMappingError(Exception):
    """Raised when mapped columns are missing or conflict."""


@dataclass
class MappingValidation:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not self.errors


def normalise_name(value: object) -> str:
    """Lower-case a column name and collapse punctuation into single spaces."""
    text = str(value).strip().lower()
    text = text.replace("%", " percent ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _dedupe_columns(columns: list[object]) -> list[str]:
    cleaned: list[str] = []
    for index, column in enumerate(columns, start=1):
        name = str(column).replace("\u200b", "").strip()
        name = re.sub(r"[\x00-\x1f\x7f]", " ", name)
        name = re.sub(r"\s+", " ", name).strip()
        if not name or name.lower().startswith("unnamed:"):
            name = f"Column {index}"
        candidate = name
        suffix = 2
        while candidate in cleaned:
            candidate = f"{name} ({suffix})"
            suffix += 1
        cleaned.append(candidate)
    return cleaned


def _sniff_delimiter(sample: str) -> str:
    """Detect common delimiters without relying on file extensions."""
    if "\n" in sample and len(sample) > 1000:
        sample = sample.rsplit("\n", 1)[0]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        first_line = sample.splitlines()[0] if sample.splitlines() else ""
        for candidate in (",", ";", "\t", "|"):
            if candidate in first_line:
                return candidate
        return ","


def validate_file(filename: str, size: int, max_size_bytes: int = MAX_FILE_SIZE_BYTES) -> None:
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise DataLoadError(
            f"Unsupported file type '{extension or 'none'}'. Upload a CSV, XLSX or XLS file ({supported})."
        )
    if size <= 0:
        raise DataLoadError("The uploaded file is empty.")
    if size > max_size_bytes:
        max_mb = max_size_bytes / 1_048_576
        raise DataLoadError(
            f"The file is {size / 1_048_576:.1f} MB. The maximum allowed size is {max_mb:.0f} MB."
        )


def _candidate_encodings(file_bytes: bytes) -> tuple[str, ...]:
    if file_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
        return ("utf-16", "utf-8-sig", "utf-8", "cp1252", "latin-1")
    return ("utf-8-sig", "utf-8", "cp1252", "latin-1")


def _decode_prefix(sample_bytes: bytes, encoding: str) -> str:
    decoder = codecs.getincrementaldecoder(encoding)()
    return decoder.decode(sample_bytes, final=False)


def _read_csv(file_bytes: bytes, *, as_text: bool = True) -> pd.DataFrame:
    encodings = _candidate_encodings(file_bytes)
    decoded_for_sniff = None
    chosen_encoding = encodings[0]
    for encoding in encodings:
        try:
            decoded_for_sniff = _decode_prefix(file_bytes[:131_072], encoding)
            chosen_encoding = encoding
            break
        except UnicodeDecodeError:
            continue
    if decoded_for_sniff is None:
        raise DataLoadError("The CSV encoding could not be detected. Re-save the file as UTF-8.")

    delimiter = _sniff_delimiter(decoded_for_sniff)
    last_error: Exception | None = None
    tried: list[str] = []
    for encoding in (chosen_encoding, *encodings):
        if encoding in tried:
            continue
        tried.append(encoding)
        for sep_try, engine_try, bad_lines in (
            (delimiter, "c", "error"),
            (",", "c", "error"),
            (None, "python", "skip"),
        ):
            if sep_try == "," and delimiter == ",":
                continue
            try:
                return pd.read_csv(
                    io.BytesIO(file_bytes),
                    encoding=encoding,
                    sep=sep_try,
                    engine=engine_try,
                    dtype=str if as_text else None,
                    keep_default_na=True,
                    on_bad_lines=bad_lines,
                    skipinitialspace=(engine_try == "c"),
                )
            except UnicodeDecodeError as exc:
                last_error = exc
                break
            except pd.errors.EmptyDataError as exc:
                raise DataLoadError("The CSV file contains no data.") from exc
            except pd.errors.ParserError as exc:
                last_error = exc
                continue
            except Exception as exc:  # pragma: no cover - defensive boundary
                last_error = exc
                continue
    raise DataLoadError(f"The CSV file could not be read: {last_error}")


def _read_excel(file_bytes: bytes, extension: str, *, as_text: bool = True) -> pd.DataFrame:
    engine = "xlrd" if extension == ".xls" else "openpyxl"
    try:
        return pd.read_excel(
            io.BytesIO(file_bytes),
            sheet_name=0,
            engine=engine,
            dtype=str if as_text else None,
        )
    except ImportError as exc:
        raise DataLoadError(
            "Excel support is not installed. Install the project requirements and try again."
        ) from exc
    except Exception as exc:
        raise DataLoadError(
            "The spreadsheet could not be read. Ensure it is a valid, unencrypted Excel file "
            "and that the first sheet contains the data."
        ) from exc


def read_tabular_file(
    file_bytes: bytes,
    filename: str,
    *,
    max_size_bytes: int = MAX_FILE_SIZE_BYTES,
    max_rows: int = MAX_ROWS,
    as_text: bool = True,
) -> pd.DataFrame:
    """Validate and parse a CSV/XLSX/XLS upload into a cleaned-header DataFrame."""
    validate_file(filename, len(file_bytes), max_size_bytes=max_size_bytes)
    extension = Path(filename).suffix.lower()
    if extension == ".csv":
        frame = _read_csv(file_bytes, as_text=as_text)
    else:
        frame = _read_excel(file_bytes, extension, as_text=as_text)

    if frame is None or frame.empty:
        raise DataLoadError("The dataset contains no rows.")

    frame = frame.dropna(axis=0, how="all").dropna(axis=1, how="all")
    if frame.empty:
        raise DataLoadError("The dataset contains no usable rows or columns.")

    if len(frame) > max_rows:
        raise DataLoadError(
            f"The dataset contains {len(frame):,} rows, above the {max_rows:,}-row limit. "
            "Split the file or aggregate it before uploading."
        )
    if frame.shape[1] > 300:
        raise DataLoadError("The dataset has more than 300 columns, which is beyond the supported limit.")

    frame.columns = _dedupe_columns(list(frame.columns))
    return frame.reset_index(drop=True)


def read_dataset(file_bytes: bytes, filename: str) -> pd.DataFrame:
    """Read a CSV/XLSX/XLS upload into a string-typed DataFrame.

    Reading as text preserves identifiers such as leading zeros and lets the
    cleaning layer perform explicit, auditable numeric and date conversion.
    """
    return read_tabular_file(file_bytes, filename, as_text=True)


def file_signature(file_bytes: bytes, filename: str) -> str:
    digest = hashlib.sha256(file_bytes).hexdigest()
    suffix = f":{digest[:20]}:{len(file_bytes)}"
    max_name = max(1, 64 - len(suffix))
    clean_name = Path(filename).name.replace(":", "_")[:max_name]
    return f"{clean_name}{suffix}"


def _field_exclusions(field_key: str) -> tuple[str, ...]:
    return {
        "sales": ("cost", "profit", "margin", "tax", "discount", "shipping", "freight", "quantity"),
        "profit": ("margin", "rate", "percent", "pct", "ratio", "cost"),
        "unit_price": ("cost", "profit", "total", "sales", "discount"),
        "quantity": ("price", "sales", "revenue", "profit", "amount"),
        "order_id": ("customer", "product", "sku", "line"),
        "order_date": ("delivery", "delivered", "ship", "shipping", "due"),
        "discount": ("amount", "value"),
        "product": ("category", "type"),
    }.get(field_key, ())


def _score_alias(column_normalised: str, alias_normalised: str) -> int:
    """Score how strongly a source column matches a canonical alias.

    Compact comparison also handles CamelCase/underscore headers such as
    ``InvoiceNo`` and ``CustomerID`` that contain no separator characters.
    """
    padded_column = f" {column_normalised} "
    padded_alias = f" {alias_normalised} "
    compact_column = column_normalised.replace(" ", "")
    compact_alias = alias_normalised.replace(" ", "")
    if compact_column == compact_alias and compact_alias:
        return 115
    if column_normalised == alias_normalised:
        return 120
    if padded_alias in padded_column:
        # Prefer longer, more specific aliases and avoid weak one-word matches.
        return 80 + min(len(alias_normalised), 20)
    if len(alias_normalised) >= 4 and column_normalised.startswith(alias_normalised + " "):
        return 65
    if len(alias_normalised) >= 4 and column_normalised.endswith(" " + alias_normalised):
        return 65
    return 0


def detect_column_mapping(columns: list[str]) -> dict[str, str | None]:
    """Automatically map source columns to canonical fields.

    All candidates are scored globally so that an exact match such as
    "Invoice Date" beats a weak "invoice" token in an order-ID alias.
    """
    normalised_columns = {column: normalise_name(column) for column in columns}
    candidates: list[tuple[int, int, str, str]] = []

    for field_order, spec in enumerate(FIELDS):
        exclusions = _field_exclusions(spec.key)
        for column, normalised in normalised_columns.items():
            if any(term in normalised for term in exclusions):
                continue
            best = 0
            for alias in spec.aliases:
                best = max(best, _score_alias(normalised, normalise_name(alias)))
            if best:
                candidates.append((best, field_order, spec.key, column))

    candidates.sort(key=lambda item: (-item[0], item[1]))
    mapping: dict[str, str | None] = {key: None for key in FIELD_KEYS}
    used_columns: set[str] = set()
    for _score, _order, field_key, column in candidates:
        if mapping[field_key] is None and column not in used_columns:
            mapping[field_key] = column
            used_columns.add(column)
    return mapping


def validate_mapping(mapping: dict[str, str | None], columns: list[str] | None = None) -> MappingValidation:
    validation = MappingValidation()
    available = set(columns) if columns is not None else None
    sources = [source for source in mapping.values() if source]

    duplicates = {source for source in sources if sources.count(source) > 1}
    if duplicates:
        validation.errors.append(
            "The same source column is mapped more than once: " + ", ".join(sorted(duplicates)) + "."
        )

    if available is not None:
        missing = [source for source in sources if source not in available]
        if missing:
            validation.errors.append(
                "Mapped columns no longer exist in the dataset: " + ", ".join(sorted(set(missing))) + "."
            )

    has_revenue_source = bool(mapping.get("sales")) or (
        bool(mapping.get("quantity")) and bool(mapping.get("unit_price"))
    )
    if not has_revenue_source:
        validation.errors.append(
            "A revenue measure is required. Map a Sales column, or map both Quantity and Unit Price "
            "so revenue can be derived."
        )

    if not mapping.get("order_date"):
        validation.warnings.append(
            "No date column is mapped. Trend, growth and date-filter analysis will be unavailable."
        )
    if not mapping.get("product"):
        validation.warnings.append("No product column is mapped. Product-level analysis will be unavailable.")
    if not mapping.get("category"):
        validation.warnings.append("No category column is mapped. Category analysis will be unavailable.")
    if not mapping.get("region"):
        validation.warnings.append("No region column is mapped. Regional analysis will be unavailable.")
    if not mapping.get("customer"):
        validation.warnings.append("No customer column is mapped. Customer analysis will be unavailable.")
    if not mapping.get("quantity"):
        validation.warnings.append("No quantity column is mapped. Units-sold analysis will be unavailable.")
    if not mapping.get("profit"):
        validation.warnings.append(
            "No profit column is mapped. Profit and margin metrics will be hidden rather than estimated."
        )
    if not mapping.get("discount"):
        validation.warnings.append("No discount column is mapped. Discount analysis will be unavailable.")

    return validation


def apply_column_mapping(frame: pd.DataFrame, mapping: dict[str, str | None]) -> pd.DataFrame:
    """Rename mapped columns to canonical names and keep only those columns."""
    validation = validate_mapping(mapping, list(frame.columns))
    if validation.errors:
        raise ColumnMappingError(" ".join(validation.errors))

    mapping = {key: value for key, value in mapping.items() if value}
    reverse = {source: canonical for canonical, source in mapping.items()}
    if len(reverse) != len(mapping):
        raise ColumnMappingError("Each source column can only be mapped to one analytical field.")

    missing = [source for source in mapping.values() if source not in frame.columns]
    if missing:
        raise ColumnMappingError("Missing mapped columns: " + ", ".join(sorted(missing)))

    mapped = frame[list(mapping.values())].copy()
    mapped.columns = [reverse[column] for column in mapped.columns]
    return mapped.reset_index(drop=True)


def describe_mapping(mapping: dict[str, str | None]) -> dict[str, str]:
    """Return canonical-field -> source-column for mapped fields."""
    return {
        FIELD_BY_KEY[key].label: source
        for key, source in mapping.items()
        if source and key in FIELD_BY_KEY
    }
