"""Tests for dataset intelligence profiling, GMM clustering, auto-modeling, and predictive pipelines."""

from __future__ import annotations


def test_auto_model_and_intelligence_profile(client, prepared_dataset):
    # clean/activate should have auto-trained and activated a baseline segmentation model.
    active = client.get("/api/models/active").json()
    assert active is not None
    assert active["status"] == "active"

    profile = client.get("/api/intelligence/profile")
    assert profile.status_code == 200, profile.text
    payload = profile.json()
    tasks = {t["key"]: t for t in payload["tasks"]}
    assert tasks["segmentation"]["supported"] is True
    assert tasks["temporal_churn"]["supported"] is True
    assert tasks["clv_prediction"]["supported"] is True


def test_gmm_training_and_temporal_predictive_suite(client, prepared_dataset):
    # Verify GMM candidate training works cleanly.
    from app.db import SessionLocal
    from app.services import ml

    with SessionLocal() as db:
        gmm_model = ml.train_model(
            db,
            {
                "dataset_id": prepared_dataset["id"],
                "algorithms": ["gmm"],
                "k_min": 2,
                "k_max": 3,
                "max_samples": 500,
            },
        )
        assert gmm_model["algorithm"] == "gmm"
        assert gmm_model["cluster_count"] >= 2

    # Run temporal churn/propensity + CLV regression suite via API.
    resp = client.post("/api/predictive/run")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    prop = body["propensity_churn"]
    clv = body["clv_regression"]

    assert prop["split"]["train"] > 0 and prop["split"]["test"] > 0
    assert prop["test_metrics"]["roc_auc"] is not None
    assert prop["baseline_test_metrics"]["roc_auc"] is not None
    assert len(prop["feature_importance"]) >= 2
    assert clv["test_metrics"]["mae"] >= 0
    assert len(body["predictions"]) >= 30


def test_auto_analyze_end_to_end(client, sample_csv):
    up = client.post(
        "/api/datasets/upload",
        files={"file": ("auto_flow.csv", sample_csv, "text/csv")},
        data={"name": "Auto analyze fixture"},
    )
    assert up.status_code == 200, up.text
    ds_id = up.json()["id"]

    res = client.post(f"/api/datasets/{ds_id}/auto-analyze")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "complete"
    assert body["dataset"]["status"] == "ready"
    assert body["dataset"]["is_active"] is True
    assert body["model"] is not None
    assert body["kpis"]["total_customers"] >= 30
    assert len(body["insights"]) >= 1
