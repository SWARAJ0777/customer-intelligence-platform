"""Model training, assignment, analytics and reporting tests."""

from __future__ import annotations

import csv
import io


def test_training_job_produced_an_activated_model(client, trained_model):
    assert trained_model["cluster_count"] >= 2
    assert trained_model["customer_count"] >= 30
    assert len(trained_model["features"]) >= 2
    assert trained_model["metrics"]["silhouette_sample"] is not None

    active = client.get("/api/models/active").json()
    assert active is not None
    assert active["id"] == trained_model["id"]
    assert active["status"] == "active"

    jobs = client.get("/api/jobs").json()
    assert any(job["kind"] == "train_model" and job["status"] == "succeeded" for job in jobs)


def test_segment_profiles_are_populated(client, trained_model):
    response = client.get(f"/api/models/{trained_model['id']}/profiles")
    assert response.status_code == 200
    payload = response.json()
    profiles = payload["profiles"]
    assert len(profiles) == trained_model["cluster_count"]
    assert sum(profile["size"] for profile in profiles) == trained_model["customer_count"]
    for profile in profiles:
        assert profile["label"]
        assert profile["medians"]
        assert profile["revenue"] >= 0


def test_single_customer_classification_uses_segment_medians(client, trained_model):
    profiles = client.get(f"/api/models/{trained_model['id']}/profiles").json()["profiles"]
    medians = profiles[0]["medians"]
    features = {name: max(0.0, float(medians[name])) for name in trained_model["features"]}

    response = client.post("/api/assignment/classify", json={"features": features})
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["model_version"] == trained_model["version"]
    assert isinstance(payload["prediction"]["cluster_id"], int)
    assert payload["prediction"]["quality"] in {"high", "medium", "low"}
    assert payload["segment"]["label"]
    assert payload["recommendations"]
    assert payload["caveats"]


def test_bulk_assignment_handles_valid_and_invalid_rows(client, trained_model):
    profiles = client.get(f"/api/models/{trained_model['id']}/profiles").json()["profiles"]
    medians = profiles[0]["medians"]
    features = trained_model["features"]
    good_row = {name: max(0.0, float(medians[name])) for name in features}

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=features, lineterminator="\n")
    writer.writeheader()
    for _ in range(3):
        writer.writerow(good_row)
    bad_row = dict(good_row)
    bad_row[features[0]] = "not-a-number"
    writer.writerow(bad_row)

    response = client.post(
        "/api/assignment/bulk",
        files={"file": ("batch.csv", buffer.getvalue().encode("utf-8"), "text/csv")},
        data={"model_id": str(trained_model["id"])},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["total_rows"] == 4
    assert payload["valid_rows"] == 3
    assert payload["invalid_rows"] == 1
    assert payload["download_token"]

    download = client.get(f"/api/assignment/bulk/{payload['download_token']}/download")
    assert download.status_code == 200
    assert "segment" in download.text.splitlines()[0]

    semi_csv = buffer.getvalue().replace(",", ";").encode("utf-8")
    semi_resp = client.post(
        "/api/assignment/bulk",
        files={"file": ("batch_semi.csv", semi_csv, "text/csv")},
        data={"model_id": str(trained_model["id"])},
    )
    assert semi_resp.status_code == 200, semi_resp.text
    assert semi_resp.json()["valid_rows"] == 3

    bad_ext = client.post(
        "/api/assignment/bulk",
        files={"file": ("batch.txt", b"hello", "text/plain")},
        data={"model_id": str(trained_model["id"])},
    )
    assert bad_ext.status_code == 400
    assert "unsupported" in bad_ext.json()["detail"].lower()


def test_custom_segment_labels_can_be_updated(client, trained_model):
    profiles = client.get(f"/api/models/{trained_model['id']}/profiles").json()["profiles"]
    cluster_id = profiles[0]["cluster_id"]

    response = client.put(
        f"/api/models/{trained_model['id']}/labels/{cluster_id}",
        json={"label": "Test segment"},
    )
    assert response.status_code == 200, response.text
    labels = client.get(f"/api/models/{trained_model['id']}/labels").json()["labels"]
    assert str(cluster_id) in labels or cluster_id in labels
    assert "Test segment" in str(labels)


def test_lifecycle_insights_and_simulation(client, trained_model):
    lifecycle = client.get("/api/lifecycle")
    assert lifecycle.status_code == 200
    body = lifecycle.json()
    assert body.get("empty") is not True
    assert body["repeat_summary"]["repeat_customers"] >= 1
    assert body["churn_indicator"]["inactivity_window_days"] >= 1

    insights = client.get("/api/insights")
    assert insights.status_code == 200
    assert isinstance(insights.json()["insights"], list)

    simulation = client.post("/api/simulation", json={
        "frequency_uplift": 0.1, "aov_uplift": 0.05, "budget": 1000,
    })
    assert simulation.status_code == 200, simulation.text
    scenario = simulation.json()
    assert scenario.get("empty") is not True
    assert scenario["baseline_revenue"] > 0
    assert scenario["scenario_revenue"] > scenario["baseline_revenue"]
    assert scenario["disclaimer"]


def test_monitoring_reports_drift_and_model_metadata(client, trained_model):
    response = client.get("/api/monitoring")
    assert response.status_code == 200
    payload = response.json()
    assert payload["model"]["id"] == trained_model["id"]
    assert payload["feature_drift"]
    assert payload["warnings"]
    assert "PSI" in payload["method"]


def test_pseudonymisation_masks_customer_ids_in_exports(client, trained_model):
    client.put("/api/settings/pseudonymise_customers", json={"value": True})
    try:
        response = client.post("/api/reports/generate", json={
            "kind": "customers", "format": "csv",
        })
        assert response.status_code == 200, response.text
        report = response.json()
        download = client.get(f"/api/reports/download/{report['filename']}")
        assert download.status_code == 200
        text = download.text
        assert "cust_" in text
        assert "C1000" not in text
    finally:
        client.put("/api/settings/pseudonymise_customers", json={"value": False})


def test_reports_generate_and_download_for_each_format(client, trained_model):
    for fmt in ("csv", "xlsx", "pdf"):
        response = client.post("/api/reports/generate", json={
            "kind": "segmentation", "format": fmt,
        })
        assert response.status_code == 200, f"{fmt}: {response.text}"
        result = response.json()
        assert result["filename"].endswith(f".{fmt}")
        assert result["bytes"] > 0

        download = client.get(f"/api/reports/download/{result['filename']}")
        assert download.status_code == 200
        assert len(download.content) == result["bytes"]
