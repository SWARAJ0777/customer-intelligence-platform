"""Ingestion, cleaning, quality and dashboard tests on the prepared fixture."""

from __future__ import annotations


def test_upload_detects_the_canonical_mapping(client, prepared_dataset):
    dataset = prepared_dataset
    assert dataset["status"] == "ready"
    mapping = dataset["mapping"]
    for key in ("order_id", "order_date", "quantity", "unit_price", "customer", "region"):
        assert mapping.get(key), f"expected automatic mapping for {key}"

    profile = dataset["profile"]
    assert profile["clean_rows"] > 0
    assert profile["customers"] >= 30
    assert profile["orders"] > 0
    assert profile["revenue"] > 0
    assert profile["date_min"] and profile["date_max"]


def test_quality_report_is_transparent(client, prepared_dataset):
    response = client.get(f"/api/datasets/{prepared_dataset['id']}/quality")
    assert response.status_code == 200
    payload = response.json()
    report = payload["report"]

    # Cancellations and rows without a customer are excluded after the core
    # cleaning pass, and every excluded record is counted.
    assert report["excluded_records_total"] >= 2
    assert report["rows_in"] - report["excluded_records_total"] == prepared_dataset["row_count"]
    assert report["cancellation_rows_excluded"] >= 1
    assert report["duplicate_rows_found"] >= 1
    # Duplicates are retained by default and this must be explained.
    assert any("duplicate" in note.lower() for note in report["notes"])
    assert payload["capabilities"]["derived_revenue"] is True


def test_preview_matches_the_cleaned_row_count(client, prepared_dataset):
    response = client.get(f"/api/datasets/{prepared_dataset['id']}/preview", params={"limit": 5})
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == prepared_dataset["row_count"]
    assert len(payload["rows"]) == 5
    assert "customer" in payload["columns"]
    assert "sales" in payload["columns"]


def test_filter_options_expose_real_values(client, prepared_dataset):
    response = client.get(f"/api/datasets/{prepared_dataset['id']}/options")
    assert response.status_code == 200
    payload = response.json()
    assert payload["region"]
    assert any("United Kingdom" in str(item) for item in payload["region"])


def test_dashboard_kpis_and_charts(client, prepared_dataset):
    response = client.get("/api/analytics/dashboard")
    assert response.status_code == 200
    payload = response.json()
    assert payload.get("empty") is not True

    kpis = payload["kpis"]
    assert kpis["total_customers"] == prepared_dataset["profile"]["customers"]
    assert kpis["total_revenue"] > 0
    assert kpis["orders"] > 0
    assert kpis["average_order_value"] > 0

    charts = payload["charts"]
    for name in ("revenue_trend", "segment_distribution", "category_revenue",
                 "region_revenue", "product_revenue", "top_customers"):
        assert name in charts


def test_customer_table_search_and_sort(client, prepared_dataset):
    response = client.get("/api/analytics/customers", params={
        "search": "C100", "sort": "monetary", "order": "desc", "limit": 5,
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] >= 1
    assert all("C100" in row["customer"] for row in payload["rows"])


def test_dashboard_respects_region_filter(client):
    response = client.get("/api/analytics/dashboard", params={"regions": "Germany"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["kpis"]["total_customers"] > 0
    assert payload["kpis"]["total_customers"] < 36
