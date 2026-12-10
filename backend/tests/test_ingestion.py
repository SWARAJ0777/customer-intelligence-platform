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


def test_upload_supports_semicolon_csv_long_names_and_utf8_boundary(client):
    from app.core.data_loader import file_signature

    long_name = "very_long_retail_export_filename_exceeding_sixty_four_characters.csv"
    sig = file_signature(b"a;b\n1;2\n", long_name)
    assert len(sig) <= 64

    # Place multi-byte UTF-8 text straddling the 131,072-byte sniffing boundary.
    prefix_row = "INV1;SKU1;Café Mug;2;2024-05-01;10.0;CUST1;France\n".encode("utf-8")
    repeat_count = (131_072 // len(prefix_row)) + 5
    csv_bytes = (
        "InvoiceNo;StockCode;Description;Quantity;InvoiceDate;UnitPrice;CustomerID;Country\n".encode("utf-8")
        + prefix_row * repeat_count
    )

    upload = client.post(
        "/api/datasets/upload",
        files={"file": (long_name, csv_bytes, "text/csv")},
    )
    assert upload.status_code == 200, upload.text
    first = upload.json()
    assert first["already_exists"] is False
    assert first["row_count"] == repeat_count
    assert "Café Mug" in str(first["profile"]["raw_preview"][0])

    duplicate = client.post(
        "/api/datasets/upload",
        files={"file": (long_name, csv_bytes, "text/csv")},
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["id"] == first["id"]
    assert duplicate.json()["already_exists"] is True

    empty_resp = client.post(
        "/api/datasets/upload",
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert empty_resp.status_code == 400
    assert "empty" in empty_resp.json()["detail"].lower()


def test_demo_import_falls_back_to_bundled_uci_sample(client, monkeypatch):
    from app.services import datasets as ds_service

    # Point _resolve_demo_csv to the bundled sample directly to simulate a clean
    # deployment (such as Vercel) where data/raw/online_retail_uci.csv is absent.
    assert ds_service.BUNDLED_SAMPLE_CSV.is_file()
    monkeypatch.setattr(
        ds_service,
        "_resolve_demo_csv",
        lambda: (ds_service.BUNDLED_SAMPLE_CSV, "UCI Online Retail (12k genuine sample)"),
    )
    resp = client.post("/api/datasets/demo/import")
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["status"] == "ready"
    assert payload["row_count"] > 1000


def test_chunked_upload_assembles_and_registers_dataset(client):
    csv_bytes = (
        b"InvoiceNo,Quantity,UnitPrice,CustomerID\n"
        b"INV-C1,2,10.00,CUST-C1\n"
        b"INV-C2,3,15.00,CUST-C2\n"
    )
    mid = len(csv_bytes) // 2
    upload_id = "chunktest1234"
    r1 = client.post(
        "/api/datasets/upload/chunk",
        data={"upload_id": upload_id, "chunk_index": "0"},
        files={"chunk": ("chunked.csv", csv_bytes[:mid], "application/octet-stream")},
    )
    assert r1.status_code == 200, r1.text
    r2 = client.post(
        "/api/datasets/upload/chunk",
        data={"upload_id": upload_id, "chunk_index": "1"},
        files={"chunk": ("chunked.csv", csv_bytes[mid:], "application/octet-stream")},
    )
    assert r2.status_code == 200, r2.text

    done = client.post(
        "/api/datasets/upload/complete",
        data={"upload_id": upload_id, "total_chunks": "2", "filename": "chunked.csv"},
    )
    assert done.status_code == 200, done.text
    assert done.json()["row_count"] == 2


def test_different_schema_detection_and_60mb_limit(client):
    from app.core.data_loader import validate_file, DataLoadError
    import pytest

    with pytest.raises(DataLoadError, match="60 MB"):
        validate_file("huge.csv", 61 * 1024 * 1024)

    bigmart_csv = (
        b"Item_Identifier,Item_Type,Item_MRP,Outlet_Identifier,Item_Outlet_Sales\n"
        b"FDX01,Dairy,249.80,OUT049,3735.13\n"
        b"NCD19,Household,53.86,OUT018,443.42\n"
    )
    up = client.post(
        "/api/datasets/upload",
        files={"file": ("bigmart_sample.csv", bigmart_csv, "text/csv")},
    )
    assert up.status_code == 200, up.text
    mapping = up.json()["mapping"]
    assert mapping["sales"] == "Item_Outlet_Sales"
    assert mapping["category"] == "Item_Type"
    assert mapping["unit_price"] == "Item_MRP"
    assert mapping["region"] == "Outlet_Identifier"

    cleaned = client.post(f"/api/datasets/{up.json()['id']}/clean", json={})
    assert cleaned.status_code == 200, cleaned.text
    assert cleaned.json()["row_count"] == 2
