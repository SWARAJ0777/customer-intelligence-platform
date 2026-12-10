"""REST API for the customer intelligence platform."""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import schemas
from ..config import settings
from ..db import get_db
from ..models import User
from ..security import current_user, hash_password, login, require_admin
from ..services import (
    analytics,
    assignment,
    datasets,
    insights,
    intelligence,
    jobs,
    lifecycle as lifecycle_service,
    ml,
    monitoring,
    predictive,
    reports,
    simulation,
    system,
)

router = APIRouter(prefix="/api")


def parse_filters(request: Request) -> dict[str, Any]:
    query = request.query_params
    result: dict[str, Any] = {}
    for key in ("date_start", "date_end"):
        if query.get(key):
            result[key] = query.get(key)
    for plural, singular in (("categories", "category"), ("regions", "region"),
                             ("products", "product"), ("segments", "segment")):
        values = query.get(plural) or query.get(singular)
        if values:
            result[plural] = [value for value in str(values).split(",") if value.strip()]
    for key in ("spending_min", "spending_max", "frequency_min", "frequency_max", "max_recency_days"):
        if query.get(key) not in (None, ""):
            result[key] = query.get(key)
    return result


def _owner(user: User | None) -> int | None:
    return user.id if user is not None else None


# ---------------------------------------------------------------------------
# System and authentication
# ---------------------------------------------------------------------------

@router.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat(), "version": "1.0.0"}


@router.get("/system/info")
def system_info() -> dict[str, Any]:
    return system.system_info()


@router.get("/system/benchmark")
def benchmark() -> dict[str, Any]:
    """Time a reproducible, synthetic 100k-row aggregation workload.

    This measures the runtime environment only; it never writes business data
    and its numbers are not presented as dataset results.
    """
    rng = np.random.default_rng(42)
    n = 100_000
    synthetic = pd.DataFrame({
        "customer": [f"C{i % 5000:05d}" for i in range(n)],
        "sales": rng.gamma(2.0, 25.0, n),
        "order_id": [f"O{i // 3:06d}" for i in range(n)],
    })
    start = time.perf_counter()
    grouped = synthetic.groupby("customer").agg(revenue=("sales", "sum"), orders=("order_id", "nunique"))
    aggregation_seconds = round(time.perf_counter() - start, 4)
    from sklearn.cluster import KMeans
    from sklearn.preprocessing import StandardScaler
    values = StandardScaler().fit_transform(grouped[["revenue", "orders"]].to_numpy())
    start = time.perf_counter()
    KMeans(n_clusters=5, n_init=3, random_state=42).fit(values[:2000])
    clustering_seconds = round(time.perf_counter() - start, 4)
    return {
        "workload": "100,000 synthetic rows aggregated to 5,000 customers; K-Means on a 2,000-row sample",
        "aggregation_seconds": aggregation_seconds,
        "clustering_seconds": clustering_seconds,
        "environment": system.system_info(),
        "note": "Synthetic benchmark for hardware characterisation, not a business result.",
    }


@router.get("/auth/status")
def auth_status() -> dict[str, Any]:
    return {"enabled": settings.auth_enabled}


@router.post("/auth/login")
def auth_login(payload: schemas.LoginIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    return login(db, payload.username, payload.password)


@router.get("/auth/me")
def auth_me(user: User | None = Depends(current_user)) -> dict[str, Any]:
    if user is None:
        return {"authenticated": False, "role": "admin", "username": "local"}
    return {"authenticated": True, "role": user.role, "username": user.username}


@router.get("/users")
def list_users(db: Session = Depends(get_db), _admin: User | None = Depends(require_admin)) -> list[dict[str, Any]]:
    rows = db.scalars(select(User).order_by(User.username)).all()
    return [{"id": row.id, "username": row.username, "role": row.role, "is_active": row.is_active} for row in rows]


@router.post("/users")
def create_user(payload: schemas.UserIn, db: Session = Depends(get_db),
                _admin: User | None = Depends(require_admin)) -> dict[str, Any]:
    if payload.role not in {"admin", "analyst", "viewer"}:
        raise ValueError("Role must be admin, analyst or viewer.")
    if db.scalar(select(User).where(User.username == payload.username)):
        raise ValueError("That username already exists.")
    row = User(username=payload.username, password_hash=hash_password(payload.password), role=payload.role)
    db.add(row)
    db.commit()
    return {"id": row.id, "username": row.username, "role": row.role}


# ---------------------------------------------------------------------------
# Dataset management
# ---------------------------------------------------------------------------

@router.get("/datasets")
def list_datasets(db: Session = Depends(get_db), _user: User | None = Depends(current_user)) -> list[dict[str, Any]]:
    return datasets.list_datasets(db)


@router.post("/datasets/upload")
async def upload_dataset(file: UploadFile = File(...), name: str | None = Form(None),
                         db: Session = Depends(get_db),
                         user: User | None = Depends(current_user)) -> dict[str, Any]:
    payload = await file.read()
    return datasets.save_upload(db, payload, file.filename or "dataset.csv", name, owner_id=_owner(user))


@router.post("/datasets/upload/chunk")
async def upload_dataset_chunk(
    upload_id: str = Form(...),
    chunk_index: int = Form(...),
    chunk: UploadFile = File(...),
    _user: User | None = Depends(current_user),
) -> dict[str, Any]:
    payload = await chunk.read()
    return datasets.save_upload_chunk(upload_id, chunk_index, payload)


@router.post("/datasets/upload/complete")
def complete_dataset_upload(
    upload_id: str = Form(...),
    total_chunks: int = Form(...),
    filename: str = Form(...),
    name: str | None = Form(None),
    db: Session = Depends(get_db),
    user: User | None = Depends(current_user),
) -> dict[str, Any]:
    return datasets.complete_chunked_upload(
        db, upload_id, total_chunks, filename, name, owner_id=_owner(user)
    )


@router.post("/datasets/demo/import")
def import_demo(db: Session = Depends(get_db), user: User | None = Depends(current_user)) -> dict[str, Any]:
    result = datasets.import_demo_dataset(db)
    row = db.get(datasets.Dataset, result["id"])
    row.owner_id = _owner(user)
    db.commit()
    return result


@router.get("/datasets/{dataset_id}")
def get_dataset(dataset_id: int, db: Session = Depends(get_db),
                _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return datasets._dataset_dict(datasets.get_dataset(db, dataset_id))


@router.post("/datasets/{dataset_id}/clean")
def clean_dataset(dataset_id: int, payload: schemas.CleanIn, db: Session = Depends(get_db),
                  _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return datasets.clean_dataset_record(
        db, dataset_id, payload.mapping,
        date_format=payload.date_format or "auto",
        remove_duplicates=payload.drop_duplicates,
        exclude_cancellations=payload.exclude_cancellations,
    )


@router.post("/datasets/{dataset_id}/activate")
def activate_dataset(dataset_id: int, db: Session = Depends(get_db),
                     _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return datasets.activate_dataset(db, dataset_id)


@router.post("/datasets/{dataset_id}/auto-analyze")
def auto_analyze_dataset(dataset_id: int, db: Session = Depends(get_db),
                         _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return datasets.auto_analyze_dataset(db, dataset_id)


@router.delete("/datasets/{dataset_id}")
def delete_dataset(dataset_id: int, db: Session = Depends(get_db),
                   _admin: User | None = Depends(require_admin)) -> dict[str, Any]:
    return {"deleted": datasets.delete_dataset(db, dataset_id)}


@router.get("/datasets/{dataset_id}/preview")
def preview_dataset(dataset_id: int, offset: int = 0, limit: int = 50,
                    db: Session = Depends(get_db),
                    _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return datasets.dataset_preview(dataset_id, offset, limit)


@router.get("/datasets/{dataset_id}/quality")
def dataset_quality(dataset_id: int, db: Session = Depends(get_db),
                    _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return datasets.dataset_quality(dataset_id, db)


@router.get("/datasets/{dataset_id}/options")
def dataset_options(dataset_id: int, db: Session = Depends(get_db),
                    _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return datasets.filter_options(dataset_id, db)


@router.get("/datasets/{dataset_id}/download")
def download_dataset(dataset_id: int, db: Session = Depends(get_db),
                     _user: User | None = Depends(current_user)) -> FileResponse:
    row = datasets.get_dataset(db, dataset_id)
    path = settings.data_dir / row.stored_path
    return FileResponse(path, filename=row.original_filename, media_type="application/octet-stream")


# ---------------------------------------------------------------------------
# Dashboard and customer analytics
# ---------------------------------------------------------------------------

@router.get("/analytics/dashboard")
def get_dashboard(request: Request, db: Session = Depends(get_db),
                  _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return analytics.dashboard(db, parse_filters(request))


@router.get("/analytics/customers")
def get_customers(request: Request, search: str = "", sort: str = "monetary", order: str = "desc",
                  offset: int = 0, limit: int = 50, db: Session = Depends(get_db),
                  _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return analytics.customers_table(db, parse_filters(request), search=search, sort=sort,
                                     order=order, offset=offset, limit=limit)


@router.get("/analytics/filters")
def analytics_filters(db: Session = Depends(get_db),
                      _user: User | None = Depends(current_user)) -> dict[str, Any]:
    dataset = datasets.require_active_dataset(db)
    result = datasets.filter_options(dataset.id, db)
    model = ml.get_active_model(db)
    if model is not None:
        from ..models import SegmentLabel
        result["segment"] = [
            {"id": row.cluster_id, "label": row.label}
            for row in db.scalars(select(SegmentLabel).where(SegmentLabel.model_version_id == model.id)).all()
        ]
    return result


@router.get("/analytics/features")
def analytics_features(db: Session = Depends(get_db),
                       _user: User | None = Depends(current_user)) -> dict[str, Any]:
    from ..services.features import feature_descriptions
    dataset = datasets.require_active_dataset(db)
    caps = json.loads(dataset.capabilities_json)
    allowed = {key for key, value in caps.items() if value}
    from ..services.features import FEATURE_SPECS
    available = [
        {"name": spec.name, "label": spec.label, "description": spec.description}
        for spec in FEATURE_SPECS
        if all((need in allowed) for need in spec.requires)
    ]
    return {"available": available, "definitions": feature_descriptions([item["name"] for item in available])}


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

def _train_runner(db: Session, payload: dict[str, Any], progress):
    return ml.train_model(db, payload, progress)


@router.post("/models/train")
def train(payload: schemas.TrainingIn, db: Session = Depends(get_db),
          user: User | None = Depends(current_user)) -> dict[str, Any]:
    return jobs.start_job(db, "train_model", payload.model_dump(), _train_runner, _owner(user))


@router.get("/models")
def list_models(db: Session = Depends(get_db),
                _user: User | None = Depends(current_user)) -> list[dict[str, Any]]:
    return ml.list_models(db)


@router.get("/models/active")
def active_model(db: Session = Depends(get_db),
                 _user: User | None = Depends(current_user)) -> dict[str, Any] | None:
    model = ml.get_active_model(db)
    return ml.model_dict(model) if model else None


@router.get("/models/{model_id}")
def get_model(model_id: int, db: Session = Depends(get_db),
              _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return ml.model_dict(ml.get_model(db, model_id))


@router.get("/models/{model_id}/profiles")
def model_profiles(model_id: int, db: Session = Depends(get_db),
                   _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return ml.model_profiles(db, model_id)


@router.post("/models/{model_id}/activate")
def activate_model(model_id: int, db: Session = Depends(get_db),
                   _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return ml.activate_model(db, model_id)


@router.get("/models/{model_id}/labels")
def get_labels(model_id: int, db: Session = Depends(get_db),
               _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return {"labels": ml.custom_labels(db, model_id)}


@router.put("/models/{model_id}/labels/{cluster_id}")
def set_label(model_id: int, cluster_id: int, payload: schemas.LabelIn,
              db: Session = Depends(get_db),
              _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return ml.set_custom_label(db, model_id, cluster_id, payload.label)


@router.delete("/models/{model_id}")
def delete_model(model_id: int, db: Session = Depends(get_db),
                 _admin: User | None = Depends(require_admin)) -> dict[str, Any]:
    return {"deleted": ml.delete_model(db, model_id)}


# ---------------------------------------------------------------------------
# Assignment
# ---------------------------------------------------------------------------

@router.post("/assignment/classify")
def classify(payload: schemas.ClassifyIn, model_id: int | None = None,
             db: Session = Depends(get_db),
             _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return assignment.classify_customer(db, payload.features, model_id)


@router.post("/assignment/bulk")
async def bulk_assign(file: UploadFile = File(...), model_id: int | None = Form(None),
                      db: Session = Depends(get_db),
                      _user: User | None = Depends(current_user)) -> dict[str, Any]:
    payload = await file.read()
    if len(payload) > 60 * 1024 * 1024:
        raise ValueError("The batch file exceeds the 60 MB limit.")
    return assignment.bulk_assign(db, payload, file.filename or "batch.csv", model_id)


@router.get("/assignment/bulk/{token}/download")
def download_bulk(token: str, _user: User | None = Depends(current_user)) -> FileResponse:
    path = assignment.bulk_result_file(token)
    return FileResponse(path, filename=f"customer_assignments_{token}.csv", media_type="text/csv")


# ---------------------------------------------------------------------------
# Lifecycle, insights, simulation, monitoring
# ---------------------------------------------------------------------------

@router.get("/lifecycle")
def lifecycle(request: Request, db: Session = Depends(get_db),
              _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return lifecycle_service.lifecycle_analysis(db, parse_filters(request))


@router.get("/insights")
def get_insights(request: Request, db: Session = Depends(get_db),
                 _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return insights.generate_insights(db, parse_filters(request))


@router.post("/simulation")
def simulate(payload: schemas.SimulationIn, db: Session = Depends(get_db),
             _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return simulation.simulate(db, payload.model_dump(), payload.filters)


@router.get("/monitoring")
def monitoring_report(model_id: int | None = None, recent_days: int = 90,
                      db: Session = Depends(get_db),
                      _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return monitoring.monitoring_report(db, model_id, recent_days)


@router.get("/intelligence/profile")
def dataset_intelligence(dataset_id: int | None = None,
                         db: Session = Depends(get_db),
                         _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return intelligence.profile_dataset_intelligence(db, dataset_id)


@router.post("/predictive/run")
def run_predictive(dataset_id: int | None = None,
                   target_column: str | None = None,
                   db: Session = Depends(get_db),
                   _user: User | None = Depends(current_user)) -> dict[str, Any]:
    if target_column:
        return predictive.run_supervised_target_pipeline(db, target_column, dataset_id)
    return predictive.run_temporal_predictive_suite(db, dataset_id)


# ---------------------------------------------------------------------------
# Reports and jobs
# ---------------------------------------------------------------------------

@router.post("/reports/generate")
def generate_report(payload: schemas.ReportIn, db: Session = Depends(get_db),
                    _user: User | None = Depends(current_user)) -> dict[str, Any]:
    result = reports.generate(db, payload.kind, payload.format, payload.filters, payload.options)
    return result


@router.get("/reports/download/{filename}")
def download_report(filename: str, _user: User | None = Depends(current_user)) -> FileResponse:
    if Path(filename).name != filename or not filename.endswith((".csv", ".xlsx", ".pdf")):
        raise HTTPException(status_code=400, detail="Invalid report filename.")
    path = settings.report_dir / filename
    if not path.exists():
        raise LookupError("Report not found.")
    return FileResponse(path, filename=filename)


@router.get("/jobs")
def list_jobs(db: Session = Depends(get_db),
              _user: User | None = Depends(current_user)) -> list[dict[str, Any]]:
    return jobs.list_jobs(db)


@router.get("/jobs/{job_id}")
def job_status(job_id: str, db: Session = Depends(get_db),
               _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return jobs.job_status(db, job_id)


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str, db: Session = Depends(get_db),
               _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return {"cancelled": jobs.cancel_job(db, job_id)}


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

@router.get("/settings")
def get_settings(db: Session = Depends(get_db),
                 _user: User | None = Depends(current_user)) -> dict[str, Any]:
    return system.get_all_settings(db)


@router.put("/settings/{key}")
def update_setting(key: str, payload: schemas.SettingIn, db: Session = Depends(get_db),
                   _admin: User | None = Depends(require_admin)) -> dict[str, Any]:
    return system.set_setting(db, key, payload.value)
