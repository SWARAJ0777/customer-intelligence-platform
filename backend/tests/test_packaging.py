"""Packaging checks that do not require a running Docker daemon.

The compose file is validated with ``docker compose config`` when the Docker CLI
is installed (this parses the file without starting containers). A lightweight
structural check always runs so packaging regressions are caught everywhere.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_packaging_files_describe_the_supported_stack():
    dockerfile = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    compose = (PROJECT_ROOT / "docker-compose.yml").read_text(encoding="utf-8")

    assert "frontend" in dockerfile and "dist" in dockerfile
    assert "uvicorn" in dockerfile
    assert "requirements-postgres.txt" in dockerfile
    assert "postgres" in compose
    assert "APERTURE_DATABASE_URL" in compose
    assert "./data" in compose


@pytest.mark.skipif(shutil.which("docker") is None, reason="Docker CLI is not installed.")
def test_compose_configuration_parses():
    result = subprocess.run(
        ["docker", "compose", "config", "-q"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
