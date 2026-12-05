"""End-to-end backend verification against the genuine UCI dataset.

Run from the project root:  python scripts/verify_backend.py
This exercises ingestion, cleaning, training, activation, dashboard,
assignment and report generation with real data and prints actual results.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.services import ml  # noqa: E402


def show(label: str, payload) -> None:
    text = json.dumps(payload, indent=2, default=str)
    print(f"\n=== {label} ===\n{text[:2200]}")


def main() -> int:
    started = time.perf_counter()
    with TestClient(app) as client:
        show("health", client.get("/api/health").json())
        show("system", client.get("/api/system/info").json())

        response = client.post("/api/datasets/demo/import")
        show("demo import", response.json())
        if response.status_code >= 400:
            return 1
        dataset_id = response.json()["id"]

        if response.json().get("status") == "ready":
            print("  dataset already cleaned; skipping repeat cleaning")
            response = client.get(f"/api/datasets/{dataset_id}")
        else:
            response = client.post(f"/api/datasets/{dataset_id}/clean", json={
                "drop_duplicates": False, "exclude_cancellations": True,
            })
        show("clean", response.json())
        if response.status_code >= 400:
            return 1
        client.post(f"/api/datasets/{dataset_id}/activate")
        show("preview", client.get(f"/api/datasets/{dataset_id}/preview", params={"limit": 3}).json())

        with SessionLocal() as db:
            existing = ml.get_active_model(db)
            if existing is not None:
                model = ml.model_dict(existing)
                print(f"  using existing active model {model['version']}")
            else:
                model = ml.train_model(
                    db,
                    {"dataset_id": dataset_id, "algorithms": ["kmeans", "minibatch_kmeans"],
                     "k_min": 2, "k_max": 6, "max_samples": 3000, "notes": "verification run"},
                    lambda pct, message: print(f"  train {pct:3d}% {message}"),
                )
        show("trained model", {key: model[key] for key in
                               ("version", "algorithm", "cluster_count", "customer_count", "training_seconds")})
        show("activation", client.post(f"/api/models/{model['id']}/activate").json())
        profiles = client.get(f"/api/models/{model['id']}/profiles").json()
        show("profiles", [{"label": p["auto_label"], "size": p["size"], "revenue": round(p["revenue"], 2)} for p in profiles["profiles"]])

        dashboard = client.get("/api/analytics/dashboard").json()
        show("dashboard KPIs", dashboard.get("kpis"))
        show("dashboard segments", dashboard.get("charts", {}).get("segment_distribution"))

        features = client.get("/api/analytics/features").json()
        sample = {item["name"]: 10.0 for item in features["available"]}
        show("classify sample", client.post("/api/assignment/classify", json={"features": sample}).json())

        show("monitoring", client.get("/api/monitoring").json())
        show("lifecycle", client.get("/api/lifecycle").json())
        show("insights count", {"count": len(client.get("/api/insights").json().get("insights", []))})
        show("simulation", client.post("/api/simulation", json={"frequency_uplift": 0.1, "aov_uplift": 0.05}).json())
        show("report", client.post("/api/reports/generate", json={"kind": "segmentation", "format": "xlsx"}).json())
    print(f"\nTotal verification time: {time.perf_counter() - started:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
