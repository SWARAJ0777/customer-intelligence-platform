"""Dataset ingestion, validation, cleaning, storage and management."""

from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import PROJECT_ROOT, settings
from ..core import analytics as core_analytics
from ..core.cleaning import Capabilities, CleaningError, clean_dataset
from ..core.config import MAX_FILE_SIZE_BYTES
from ..core.data_loader import (
    ColumnMappingError,
    DataLoadError,
    apply_column_mapping,
    detect_column_mapping,
    file_signature,
    read_dataset,
    validate_mapping,
)
from ..models import CustomerPrediction, Dataset, Job
from .utils import dataframe_records, jsonable

logger = logging.getLogger(__name__)

BUNDLED_SAMPLE_CSV = Path(__file__).resolve().parents[1] / "assets" / "online_retail_sample.csv"


def _resolve_demo_csv() -> tuple[Path, str]:
    candidates = (
        (settings.data_dir / "raw" / "online_retail_uci.csv", "UCI Online Retail (genuine)"),
        (PROJECT_ROOT / "data" / "raw" / "online_retail_uci.csv", "UCI Online Retail (genuine)"),
        (settings.data_dir / "raw" / "online_retail_sample.csv", "UCI Online Retail (12k genuine sample)"),
        (PROJECT_ROOT / "data" / "raw" / "online_retail_sample.csv", "UCI Online Retail (12k genuine sample)"),
        (BUNDLED_SAMPLE_CSV, "UCI Online Retail (12k genuine sample)"),
    )
    for path, label in candidates:
        if path.is_file():
            return path, label
    raise FileNotFoundError(
        "The UCI demo dataset is missing. Run scripts/download_uci_data.py first."
    )


def safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).name).strip("._")
    return cleaned[:120] or "dataset.csv"


def _dataset_dict(row: Dataset) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "original_filename": row.original_filename,
        "size_bytes": row.size_bytes,
        "row_count": row.row_count,
        "column_count": row.column_count,
        "status": row.status,
        "is_active": row.is_active,
        "mapping": json.loads(row.mapping_json),
        "capabilities": json.loads(row.capabilities_json),
        "quality": json.loads(row.quality_json),
        "profile": json.loads(row.profile_json),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def dataset_capabilities(row: Dataset) -> Capabilities:
    """Deserialize stored dataset capabilities into a Capabilities instance."""
    stored = json.loads(row.capabilities_json)
    return Capabilities(
        **{
            key: stored.get(key, False)
            for key in Capabilities.__dataclass_fields__
            if key != "derived_revenue"
        }
    )


def get_dataset(db: Session, dataset_id: int) -> Dataset:
    row = db.get(Dataset, dataset_id)
    if row is None:
        raise LookupError(f"Dataset {dataset_id} was not found.")
    return row


def list_datasets(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(select(Dataset).order_by(Dataset.created_at.desc())).all()
    return [_dataset_dict(row) for row in rows]


def get_active_dataset(db: Session) -> Dataset | None:
    return db.scalar(select(Dataset).where(Dataset.is_active.is_(True)).order_by(Dataset.created_at.desc()))


def require_active_dataset(db: Session) -> Dataset:
    row = get_active_dataset(db)
    if row is None or row.status != "ready":
        raise LookupError("No cleaned dataset is active. Upload and prepare a dataset first.")
    return row


def save_upload(
    db: Session,
    file_bytes: bytes,
    filename: str,
    name: str | None = None,
    *,
    owner_id: int | None = None,
) -> dict[str, Any]:
    """Persist an upload safely and auto-detect a column mapping."""
    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        raise DataLoadError(
            f"File is {len(file_bytes) / 1_048_576:.1f} MB; the limit is "
            f"{MAX_FILE_SIZE_BYTES / 1_048_576:.0f} MB."
        )
    raw = read_dataset(file_bytes, filename)  # validates type, size, structure
    signature = file_signature(file_bytes, filename)
    existing = db.scalar(select(Dataset).where(Dataset.sha256 == signature))
    if existing is not None:
        result = _dataset_dict(existing)
        result["already_exists"] = True
        return result

    stored_name = f"{signature.split(':')[1]}_{safe_filename(filename)}"
    path = settings.upload_dir / stored_name
    path.write_bytes(file_bytes)

    mapping = detect_column_mapping(list(raw.columns))
    validation = validate_mapping(mapping, list(raw.columns))
    preview = dataframe_records(raw, 12)
    profile = {
        "raw_preview": preview,
        "columns": [
            {"name": str(column), "dtype": str(raw[column].dtype),
             "non_null": int(raw[column].notna().sum()),
             "sample": jsonable(raw[column].dropna().astype(str).head(3).tolist())}
            for column in raw.columns
        ],
        "auto_mapping_warnings": validation.warnings,
        "auto_mapping_errors": validation.errors,
        "source": "user-upload",
    }
    row = Dataset(
        name=(name or Path(filename).stem)[:255],
        original_filename=safe_filename(filename),
        stored_path=str(path.relative_to(settings.data_dir)),
        size_bytes=len(file_bytes),
        sha256=signature,
        row_count=len(raw),
        column_count=raw.shape[1],
        mapping_json=json.dumps(mapping),
        capabilities_json="{}",
        quality_json="{}",
        profile_json=json.dumps(jsonable(profile)),
        status="uploaded",
        is_active=False,
        owner_id=owner_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    logger.info("Stored dataset %s with %s rows", row.id, row.row_count)
    result = _dataset_dict(row)
    result["already_exists"] = False
    return result


def _validate_upload_id(upload_id: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", upload_id):
        raise DataLoadError("Invalid upload session identifier.")
    return upload_id


def save_upload_chunk(upload_id: str, chunk_index: int, chunk_bytes: bytes) -> dict[str, Any]:
    """Persist one chunk of a multi-part dataset upload."""
    clean_id = _validate_upload_id(upload_id)
    if chunk_index < 0 or chunk_index >= 1000:
        raise DataLoadError("Invalid chunk index.")
    if not chunk_bytes:
        raise DataLoadError("Uploaded chunk is empty.")
    chunk_dir = settings.upload_dir / f".chunks_{clean_id}"
    chunk_dir.mkdir(parents=True, exist_ok=True)
    chunk_path = chunk_dir / f"{chunk_index:05d}.part"
    chunk_path.write_bytes(chunk_bytes)
    return {"upload_id": clean_id, "chunk_index": chunk_index, "bytes": len(chunk_bytes)}


def complete_chunked_upload(
    db: Session,
    upload_id: str,
    total_chunks: int,
    filename: str,
    name: str | None = None,
    *,
    owner_id: int | None = None,
) -> dict[str, Any]:
    """Assemble uploaded chunks and register the dataset."""
    clean_id = _validate_upload_id(upload_id)
    if total_chunks < 1 or total_chunks >= 1000:
        raise DataLoadError("Invalid chunk count.")
    chunk_dir = settings.upload_dir / f".chunks_{clean_id}"
    if not chunk_dir.is_dir():
        raise DataLoadError(
            "Upload chunks were not found on this server instance. Please retry the upload."
        )
    parts: list[bytes] = []
    total_size = 0
    try:
        for index in range(total_chunks):
            part_path = chunk_dir / f"{index:05d}.part"
            if not part_path.is_file():
                raise DataLoadError(f"Missing upload chunk {index + 1} of {total_chunks}. Please retry.")
            data = part_path.read_bytes()
            total_size += len(data)
            if total_size > MAX_FILE_SIZE_BYTES:
                raise DataLoadError(
                    f"File exceeds the {MAX_FILE_SIZE_BYTES / 1_048_576:.0f} MB limit."
                )
            parts.append(data)
        return save_upload(db, b"".join(parts), filename, name, owner_id=owner_id)
    finally:
        for leftover in chunk_dir.glob("*.part"):
            leftover.unlink(missing_ok=True)
        try:
            chunk_dir.rmdir()
        except OSError:
            pass


def import_demo_dataset(db: Session) -> dict[str, Any]:
    """Register, clean and activate the genuine UCI Online Retail dataset."""
    demo_path, display_name = _resolve_demo_csv()
    raw_bytes = demo_path.read_bytes()
    signature = file_signature(raw_bytes, demo_path.name)
    existing = db.scalar(select(Dataset).where(Dataset.sha256 == signature))
    if existing is not None:
        if existing.status != "ready":
            clean_dataset_record(db, existing.id, json.loads(existing.mapping_json) if existing.mapping_json else None)
            db.refresh(existing)
        if get_active_dataset(db) is None:
            return activate_dataset(db, existing.id)
        return _dataset_dict(existing)

    result = save_upload(db, raw_bytes, demo_path.name, name=display_name)
    dataset_id = result["id"]
    row = get_dataset(db, dataset_id)
    profile = json.loads(row.profile_json)
    profile["source"] = "UCI Machine Learning Repository, dataset 352 (CC BY 4.0)"
    row.profile_json = json.dumps(profile)
    db.commit()

    clean_dataset_record(db, dataset_id, json.loads(row.mapping_json) if row.mapping_json else None)
    if get_active_dataset(db) is None:
        return activate_dataset(db, dataset_id)
    return _dataset_dict(get_dataset(db, dataset_id))


def load_raw(dataset_id: int, db: Session) -> pd.DataFrame:
    row = get_dataset(db, dataset_id)
    path = settings.data_dir / row.stored_path
    return read_dataset(path.read_bytes(), row.original_filename)


def cleaned_path(dataset_id: int) -> Path:
    # Compressed pickle preserves pandas dtypes (including datetimes) without
    # adding a Parquet engine such as pyarrow to the deployment bundle.
    path = settings.data_dir / "cleaned" / f"dataset_{dataset_id}.pkl.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def load_cleaned(dataset_id: int) -> pd.DataFrame:
    path = cleaned_path(dataset_id)
    if path.exists():
        return pd.read_pickle(path)
    # Read caches written by older versions (Parquet) when pyarrow is available.
    legacy = settings.data_dir / "cleaned" / f"dataset_{dataset_id}.parquet"
    if legacy.exists():
        try:
            return pd.read_parquet(legacy)
        except ImportError as exc:  # pragma: no cover - only for legacy caches
            raise LookupError(
                f"Dataset {dataset_id} is cached in the legacy Parquet format. "
                "Re-upload and clean it to rebuild the cache."
            ) from exc
    raise LookupError(f"Dataset {dataset_id} has not been cleaned yet.")


def clean_dataset_record(
    db: Session,
    dataset_id: int,
    mapping: dict[str, str | None] | None = None,
    *,
    date_format: str = "auto",
    remove_duplicates: bool = False,
    exclude_cancellations: bool = True,
) -> dict[str, Any]:
    """Validate, clean and persist a canonical analytical table."""
    row = get_dataset(db, dataset_id)
    raw = load_raw(dataset_id, db)
    chosen_mapping = mapping or json.loads(row.mapping_json)
    validation = validate_mapping(chosen_mapping, list(raw.columns))
    if not validation.is_valid:
        raise ColumnMappingError(" ".join(validation.errors))

    started = time.perf_counter()
    mapped = apply_column_mapping(raw, chosen_mapping)
    cleaned = clean_dataset(
        mapped,
        chosen_mapping,
        remove_duplicates=remove_duplicates,
        date_format=date_format or "auto",
    )
    frame = cleaned.data.copy()
    excluded = 0
    if exclude_cancellations and "order_id" in frame.columns:
        cancellation = frame["order_id"].astype("string").str.upper().str.startswith("C", na=False)
        excluded = int(cancellation.sum())
        if excluded:
            frame = frame.loc[~cancellation].copy()

    if "customer" in frame.columns:
        frame = frame[frame["customer"].notna()].copy()
    if frame.empty:
        raise CleaningError("No usable transactions remain after cleaning.")

    path = cleaned_path(dataset_id)
    frame.to_pickle(path, compression="gzip")

    report = jsonable(vars(cleaned.report))
    if report.get("duplicate_rows_found") and not remove_duplicates:
        report["notes"].append(
            f"{report['duplicate_rows_found']:,} exact duplicate rows were detected but retained: "
            "without a stable line-item identifier, identical repeated purchases can be legitimate."
        )
    report["cancellation_rows_excluded"] = excluded
    report["cleaning_seconds"] = round(time.perf_counter() - started, 3)
    report["excluded_records_total"] = int(cleaned.report.rows_in - len(frame))
    caps = jsonable(vars(cleaned.capabilities))
    profile = json.loads(row.profile_json)
    valid_dates = frame["order_date"].dropna() if "order_date" in frame.columns else pd.Series(dtype="datetime64[ns]")
    profile.update({
        "date_min": valid_dates.min().isoformat() if not valid_dates.empty else None,
        "date_max": valid_dates.max().isoformat() if not valid_dates.empty else None,
        "clean_rows": len(frame),
        "clean_columns": list(frame.columns),
        "customers": int(frame["customer"].nunique()) if "customer" in frame.columns else 0,
        "orders": int(frame["order_id"].nunique()) if "order_id" in frame.columns else 0,
        "revenue": float(frame["sales"].sum()),
        "revenue_basis": cleaned.revenue_basis,
    })

    row.mapping_json = json.dumps(chosen_mapping)
    row.capabilities_json = json.dumps(caps)
    row.quality_json = json.dumps(report)
    row.profile_json = json.dumps(jsonable(profile))
    row.row_count = len(frame)
    row.column_count = frame.shape[1]
    row.status = "ready"
    if get_active_dataset(db) is None:
        row.is_active = True
    db.commit()
    db.refresh(row)
    if row.is_active:
        from . import ml

        ml.auto_ensure_model(db, row.id)
    return _dataset_dict(row)


def activate_dataset(db: Session, dataset_id: int) -> dict[str, Any]:
    row = get_dataset(db, dataset_id)
    if row.status != "ready":
        raise ValueError("Only cleaned datasets can be activated.")
    for other in db.scalars(select(Dataset).where(Dataset.is_active.is_(True))).all():
        other.is_active = False
    row.is_active = True
    db.commit()
    from . import ml

    ml.auto_ensure_model(db, row.id)
    return _dataset_dict(row)


def delete_dataset(db: Session, dataset_id: int) -> bool:
    row = get_dataset(db, dataset_id)
    db.execute(CustomerPrediction.__table__.delete().where(CustomerPrediction.dataset_id == dataset_id))
    db.execute(Job.__table__.update().where(Job.dataset_id == dataset_id).values(dataset_id=None))
    db.delete(row)
    db.commit()
    for path in (
        settings.upload_dir / Path(row.stored_path).name,
        cleaned_path(dataset_id),
        settings.data_dir / "cleaned" / f"dataset_{dataset_id}.parquet",
    ):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not remove %s", path)
    return True


def dataset_preview(dataset_id: int, offset: int = 0, limit: int = 50) -> dict[str, Any]:
    frame = load_cleaned(dataset_id)
    total = len(frame)
    subset = frame.iloc[max(0, offset): max(0, offset) + min(int(limit), 1000)]
    return {
        "total": total,
        "offset": offset,
        "limit": min(int(limit), 1000),
        "columns": list(frame.columns),
        "rows": dataframe_records(subset, 1000),
    }


def dataset_quality(dataset_id: int, db: Session) -> dict[str, Any]:
    row = get_dataset(db, dataset_id)
    return {
        "dataset_id": dataset_id,
        "report": json.loads(row.quality_json),
        "capabilities": json.loads(row.capabilities_json),
        "profile": json.loads(row.profile_json),
    }


def filter_options(dataset_id: int, db: Session) -> dict[str, Any]:
    frame = load_cleaned(dataset_id)
    row = get_dataset(db, dataset_id)
    caps_obj = dataset_capabilities(row) if row.capabilities_json != "{}" else None
    options = core_analytics.filter_options(frame, caps_obj) if caps_obj else {}
    options["customers"] = options.get("customers", [])[:1000]
    options["products"] = options.get("products", [])[:1000]
    return jsonable(options)


def auto_analyze_dataset(db: Session, dataset_id: int) -> dict[str, Any]:
    """Automatically validate, clean, activate, model, and generate initial results."""
    from . import analytics, insights, intelligence, ml

    row = get_dataset(db, dataset_id)
    mapping = json.loads(row.mapping_json) if row.mapping_json else {}
    if row.status != "ready":
        raw = load_raw(dataset_id, db)
        validation = validate_mapping(mapping, list(raw.columns))
        if not validation.is_valid:
            return {
                "status": "needs_mapping",
                "dataset": _dataset_dict(row),
                "errors": validation.errors,
            }
        clean_dataset_record(db, dataset_id, mapping)
        db.refresh(row)

    if not row.is_active:
        activate_dataset(db, dataset_id)
        db.refresh(row)
    else:
        ml.auto_ensure_model(db, dataset_id)

    active_model = ml.get_active_model(db)
    intel = intelligence.profile_dataset_intelligence(db, dataset_id)
    dash, _, _, _ = analytics.dashboard_with_context(db, {})
    ins = insights.generate_insights(db, {})
    return jsonable({
        "status": "complete",
        "dataset": _dataset_dict(get_dataset(db, dataset_id)),
        "model": ml.model_dict(active_model) if active_model else None,
        "intelligence": intel,
        "kpis": dash.get("kpis", {}),
        "segments": dash.get("charts", {}).get("segment_distribution", []),
        "insights": ins.get("insights", [])[:6],
    })
