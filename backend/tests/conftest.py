"""Shared pytest fixtures.

The suite runs against an isolated temporary SQLite database and data
directory so it never touches the real application data. The transaction
fixture is deterministic synthetic data generated purely to exercise the
pipeline; it is never presented as a business result. A separate test imports
the genuine UCI dataset when it is present on disk.
"""

from __future__ import annotations

import csv
import io
import os
import shutil
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

# Configure settings before importing the application. Environment variables
# take precedence over any local .env file.
_TMP = Path(tempfile.mkdtemp(prefix="aperture-tests-"))
_DATA = _TMP / "data"
os.environ["APERTURE_DATA_DIR"] = str(_DATA)
os.environ["APERTURE_DATABASE_URL"] = "sqlite:///" + (_DATA / "test.db").as_posix()
os.environ["APERTURE_AUTH_ENABLED"] = "false"
os.environ["APERTURE_LOG_LEVEL"] = "WARNING"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


def _build_sample_csv() -> bytes:
    """Create diverse, deterministic retail transactions for the pipeline.

    Three behavioural groups give the clustering step real structure:
    frequent/high-value, moderate, and infrequent/older customers.
    """
    rng_state = 7

    def jitter(step: int) -> int:
        nonlocal rng_state
        rng_state = (rng_state * 1103515245 + 12345) % (2**31)
        return (rng_state >> 16) % step

    products = [
        ("SKU-001", "Stoneware Mug", 8.50),
        ("SKU-002", "Linen Notebook", 4.25),
        ("SKU-003", "Desk Lamp", 22.00),
        ("SKU-004", "Canvas Tote", 12.75),
        ("SKU-005", "Glass Carafe", 17.40),
    ]
    countries = ["United Kingdom", "Germany", "France"]
    header = ["InvoiceNo", "StockCode", "Description", "Quantity", "InvoiceDate", "UnitPrice", "CustomerID", "Country"]
    rows: list[list[object]] = []

    for index in range(36):
        customer = f"C{1000 + index}"
        group = index % 3
        if group == 0:
            orders, spread, base_qty, price_mult = 12, 11, 6, 1.25
        elif group == 1:
            orders, spread, base_qty, price_mult = 6, 7, 3, 1.0
        else:
            orders, spread, base_qty, price_mult = 3, 2, 2, 0.85

        for order in range(orders):
            month = 0 if orders == 1 else round(order * spread / (orders - 1))
            order_date = date(2024, 1 + month, 5 + (index + order) % 20)
            invoice = f"INV{index:02d}{order:03d}"
            for line in range(1 + (order % 2)):
                sku, description, price = products[(index + order + line) % len(products)]
                quantity = base_qty + jitter(5)
                rows.append([
                    invoice, sku, description, quantity, order_date.isoformat(),
                    round(price * price_mult, 2), customer, countries[index % len(countries)],
                ])

    # A cancellation (excluded when exclude_cancellations=true), a row without
    # a customer, and one exact duplicate to exercise the quality report.
    rows.append([
        "CINV001", "SKU-001", "Stoneware Mug", -2, "2024-12-01", 8.50,
        "C1000", "United Kingdom",
    ])
    rows.append([
        "INV990", "SKU-002", "Linen Notebook", 1, "2024-12-02", 4.25,
        "", "United Kingdom",
    ])
    rows.append(list(rows[0]))

    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


@pytest.fixture(scope="session")
def sample_csv() -> bytes:
    return _build_sample_csv()


@pytest.fixture(scope="session")
def prepared_dataset(client, sample_csv):
    response = client.post(
        "/api/datasets/upload",
        files={"file": ("sample_retail.csv", sample_csv, "text/csv")},
        data={"name": "Pipeline test fixture"},
    )
    assert response.status_code == 200, response.text
    dataset = response.json()

    response = client.post(
        f"/api/datasets/{dataset['id']}/clean",
        json={"drop_duplicates": False, "exclude_cancellations": True},
    )
    assert response.status_code == 200, response.text

    response = client.post(f"/api/datasets/{dataset['id']}/activate")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture(scope="session")
def trained_model(client, prepared_dataset):
    response = client.post("/api/models/train", json={
        "dataset_id": prepared_dataset["id"],
        "algorithms": ["kmeans"],
        "k_min": 2,
        "k_max": 3,
        "max_samples": 500,
        "bootstrap_iterations": 1,
        "notes": "automated test fixture",
    })
    assert response.status_code == 200, response.text
    job_id = response.json()["job_id"]

    status: dict = {}
    deadline = time.time() + 240
    while time.time() < deadline:
        status = client.get(f"/api/jobs/{job_id}").json()
        if status.get("status") in {"succeeded", "failed", "cancelled"}:
            break
        time.sleep(0.2)
    assert status.get("status") == "succeeded", status

    model = status["result"]
    response = client.post(f"/api/models/{model['id']}/activate")
    assert response.status_code == 200, response.text
    return model


def pytest_sessionfinish(session, exitstatus):  # noqa: ARG001
    shutil.rmtree(_TMP, ignore_errors=True)
