"""System settings, seeding and environment reporting."""

from __future__ import annotations

import ctypes
import json
import os
import platform
import secrets
import sqlite3
import sys
from typing import Any

import bcrypt

from ..config import settings
from ..db import SessionLocal
from ..models import AppSetting, User
from .utils import jsonable

DEFAULT_SETTINGS: dict[str, Any] = {
    "currency": settings.default_currency,
    "reference_date": None,
    "inactivity_days": settings.inactivity_days,
    "pseudonymise_customers": False,
    "currency_symbol": settings.default_currency,
}


def seed_defaults() -> None:
    """Create the default administrator and application settings if absent."""
    session = SessionLocal()
    try:
        if session.query(User).count() == 0:
            password = os.getenv("APERTURE_ADMIN_PASSWORD", "admin123").encode("utf-8")
            session.add(
                User(
                    username=os.getenv("APERTURE_ADMIN_USER", "admin"),
                    password_hash=bcrypt.hashpw(password, bcrypt.gensalt()).decode("utf-8"),
                    role="admin",
                    is_active=True,
                )
            )
        for key, value in DEFAULT_SETTINGS.items():
            if session.get(AppSetting, key) is None:
                session.add(AppSetting(key=key, value_json=json.dumps(value)))
        session.commit()
    finally:
        session.close()


def get_setting(session, key: str, default: Any = None) -> Any:
    row = session.get(AppSetting, key)
    if row is None:
        return DEFAULT_SETTINGS.get(key, default)
    return json.loads(row.value_json)


def get_all_settings(session) -> dict[str, Any]:
    result = dict(DEFAULT_SETTINGS)
    for row in session.query(AppSetting).all():
        result[row.key] = json.loads(row.value_json)
    return jsonable(result)


def set_setting(session, key: str, value: Any) -> dict[str, Any]:
    row = session.get(AppSetting, key)
    if row is None:
        row = AppSetting(key=key, value_json="{}")
        session.add(row)
    row.value_json = json.dumps(jsonable(value))
    session.commit()
    return {key: jsonable(value)}


def _ram_gb() -> float | None:
    try:
        if platform.system() == "Windows":
            class MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = MemoryStatus()
            status.dwLength = ctypes.sizeof(MemoryStatus)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return round(status.ullTotalPhys / 1024**3, 2)
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    return round(int(line.split()[1]) / 1024**2, 2)
    except Exception:
        return None
    return None


def system_info() -> dict[str, Any]:
    """Report the actual runtime environment used for training and benchmarks."""
    import numpy as np
    import pandas as pd
    import sklearn

    db_backend = "SQLite" if settings.database_url.startswith("sqlite") else "PostgreSQL/SQLAlchemy"
    if settings.database_url.startswith("sqlite"):
        try:
            db_version = sqlite3.sqlite_version
        except Exception:
            db_version = "unknown"
    else:
        db_version = "see server"
    return {
        "application": settings.app_name,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "processor_count": os.cpu_count(),
        "total_ram_gb": _ram_gb(),
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "scikit_learn": sklearn.__version__,
        "database": db_backend,
        "database_version": db_version,
        "data_dir": str(settings.data_dir),
        "authentication_enabled": settings.auth_enabled,
    }


def generate_upload_token() -> str:
    return secrets.token_urlsafe(32)
