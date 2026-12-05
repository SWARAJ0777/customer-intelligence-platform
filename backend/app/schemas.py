"""Pydantic request/response contracts shared by the API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ApiMessage(BaseModel):
    message: str
    detail: str | None = None


class DatasetOut(BaseModel):
    id: int
    name: str
    original_filename: str
    size_bytes: int
    row_count: int
    column_count: int
    status: str
    is_active: bool
    mapping: dict[str, Any] = Field(default_factory=dict)
    capabilities: dict[str, Any] = Field(default_factory=dict)
    quality: dict[str, Any] = Field(default_factory=dict)
    profile: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class MappingIn(BaseModel):
    mapping: dict[str, str | None]


class CleanIn(BaseModel):
    mapping: dict[str, str | None] | None = None
    date_format: str | None = None
    drop_duplicates: bool = False
    exclude_cancellations: bool = True


class TrainingIn(BaseModel):
    dataset_id: int | None = None
    features: list[str] | None = None
    algorithms: list[str] = Field(default_factory=lambda: ["kmeans", "minibatch_kmeans", "agglomerative"])
    k_min: int = 2
    k_max: int = 10
    max_samples: int = 5000
    bootstrap_iterations: int = 4
    reference_date: str | None = None
    notes: str = ""


class ModelOut(BaseModel):
    id: int
    version: str
    algorithm: str
    status: str
    is_approved: bool
    cluster_count: int
    customer_count: int
    features: list[str]
    metrics: dict[str, Any]
    params: dict[str, Any]
    training_seconds: float
    dataset_id: int | None
    trained_at: str
    notes: str


class ClassifyIn(BaseModel):
    features: dict[str, float]


class BulkClassifyIn(BaseModel):
    job_id: str | None = None
    dataset_id: int | None = None
    file_name: str | None = None


class LabelIn(BaseModel):
    label: str = Field(min_length=1, max_length=120)


class SettingIn(BaseModel):
    value: Any


class SimulationIn(BaseModel):
    frequency_uplift: float = 0.0
    aov_uplift: float = 0.0
    retention_uplift: float = 0.0
    budget: float = 0.0
    allocation: dict[str, float] = Field(default_factory=dict)
    filters: dict[str, Any] = Field(default_factory=dict)


class ReportIn(BaseModel):
    kind: str
    format: str = "pdf"
    filters: dict[str, Any] = Field(default_factory=dict)
    options: dict[str, Any] = Field(default_factory=dict)


class LoginIn(BaseModel):
    username: str
    password: str


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=8, max_length=200)
    role: str = "analyst"
