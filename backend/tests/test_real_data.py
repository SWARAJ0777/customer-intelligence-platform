"""Genuine UCI Online Retail integration test.

This is skipped automatically when the real CSV is not present, so CI and fresh
clones stay fast. Run ``python scripts/download_uci_data.py`` to enable it. It
imports and cleans the real 541,909-row dataset through the public API and
checks the same numbers recorded in the README. It never activates the dataset,
so it cannot disturb the synthetic fixtures used by the rest of the suite.
"""

from __future__ import annotations

from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
UCI_CSV = PROJECT_ROOT / "data" / "raw" / "online_retail_uci.csv"

pytestmark = pytest.mark.skipif(
    not UCI_CSV.exists(),
    reason="Genuine UCI CSV not present; run scripts/download_uci_data.py to enable this test.",
)


def test_genuine_uci_dataset_cleans_to_documented_totals(client):
    with UCI_CSV.open("rb") as handle:
        response = client.post(
            "/api/datasets/upload",
            files={"file": (UCI_CSV.name, handle, "text/csv")},
            data={"name": "UCI Online Retail (integration test)"},
        )
    assert response.status_code == 200, response.text
    dataset = response.json()
    assert dataset["row_count"] == 541_909

    cleaned = client.post(
        f"/api/datasets/{dataset['id']}/clean",
        json={"drop_duplicates": False, "exclude_cancellations": True},
    )
    assert cleaned.status_code == 200, cleaned.text
    result = cleaned.json()
    profile = result["profile"]
    quality = result["quality"]

    assert result["row_count"] == 397_924
    assert profile["customers"] == 4_339
    assert profile["orders"] == 18_536
    assert profile["revenue"] == pytest.approx(8_911_407.90, rel=1e-6)
    assert profile["date_min"].startswith("2010-12-01")
    assert profile["date_max"].startswith("2011-12-09")

    assert quality["rows_in"] == 541_909
    assert quality["duplicate_rows_found"] == 5_338
    assert quality["cancellation_rows_excluded"] == 9_288
    assert quality["excluded_records_total"] == 143_985

    # The dataset must remain available for inspection without becoming active.
    preview = client.get(f"/api/datasets/{dataset['id']}/preview", params={"limit": 3})
    assert preview.status_code == 200
    assert len(preview.json()["rows"]) == 3
