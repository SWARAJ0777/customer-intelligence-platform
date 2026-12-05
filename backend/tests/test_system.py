"""System, health and error-contract tests."""

from __future__ import annotations


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"]


def test_system_info_reports_real_environment(client):
    response = client.get("/api/system/info")
    assert response.status_code == 200
    body = response.json()
    assert body["python"]
    assert body["platform"]
    assert body["processor_count"] >= 1
    assert body["pandas"] and body["numpy"] and body["scikit_learn"]


def test_auth_defaults_are_visible(client):
    status = client.get("/api/auth/status").json()
    assert status == {"enabled": False}
    me = client.get("/api/auth/me").json()
    assert me["authenticated"] is False


def test_unknown_dataset_returns_404(client):
    response = client.get("/api/datasets/999999")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_missing_frontend_build_returns_actionable_503(client, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "index_file", main.PROJECT_ROOT / "frontend" / "dist" / "__missing__.html")
    response = client.get("/some/spa/route")
    assert response.status_code == 503
    assert "npm run build" in response.json()["detail"]


def test_unknown_api_path_stays_json_404(client):
    response = client.get("/api/definitely-not-a-real-endpoint")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")


def test_invalid_report_filename_is_rejected(client):
    response = client.get("/api/reports/download/..%2Fsecret.txt")
    assert response.status_code in {400, 404}


def test_unsupported_upload_type_is_rejected(client):
    response = client.post(
        "/api/datasets/upload",
        files={"file": ("notes.txt", b"not a dataset", "text/plain")},
    )
    assert response.status_code == 400
    assert "unsupported" in response.json()["detail"].lower()


def test_cleaning_requires_a_dataset(client):
    response = client.post("/api/datasets/999999/clean", json={})
    assert response.status_code == 404


def test_classification_with_unknown_model_is_rejected(client):
    response = client.post(
        "/api/assignment/classify",
        params={"model_id": 999999},
        json={"features": {"frequency": 1}},
    )
    assert response.status_code in {400, 404}
