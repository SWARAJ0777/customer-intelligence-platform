"""Environment-driven application settings.

All paths are resolved relative to the project root so the backend behaves the
same whether it is started from ``backend/`` or from the repository root.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _default_data_dir() -> Path:
    """Return a writable data directory for the current runtime.

    Vercel Functions expose the deployment bundle as read-only and provide an
    ephemeral writable ``/tmp``. Using a temporary directory there lets the app
    start and serve requests; local runs keep the repository's ``data/`` path.
    """
    if os.environ.get("VERCEL"):
        return Path(tempfile.gettempdir()) / "aperture"
    return PROJECT_ROOT / "data"


DEFAULT_DATA_DIR = _default_data_dir()

if os.environ.get("VERCEL"):
    # Matplotlib needs a writable cache directory on serverless runtimes.
    os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "matplotlib"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_prefix="APERTURE_",
        extra="ignore",
    )

    app_name: str = "Aperture Customer Intelligence"
    data_dir: Path = DEFAULT_DATA_DIR
    database_url: str = f"sqlite:///{DEFAULT_DATA_DIR / 'aperture.db'}"

    # Authentication is opt-in. When enabled every API route (except /auth/login
    # and health) requires a bearer token; datasets are scoped to their owner.
    auth_enabled: bool = False
    token_secret: str = "replace-this-secret-in-production"
    token_ttl_minutes: int = 480

    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"
    default_currency: str = "$"
    inactivity_days: int = 90
    random_state: int = 42
    min_cluster_k: int = 2
    max_cluster_k: int = 10
    log_level: str = "INFO"

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def model_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def report_dir(self) -> Path:
        return self.data_dir / "reports"

    def ensure_dirs(self) -> None:
        for directory in (self.data_dir, self.upload_dir, self.model_dir, self.report_dir):
            directory.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
