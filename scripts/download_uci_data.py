"""Download the genuine UCI Online Retail data set (licensed CC BY 4.0).

Source: https://archive.ics.uci.edu/dataset/352/online+retail
Direct archive: https://archive.ics.uci.edu/static/public/352/online+retail.zip

The archive contains ``Online Retail.xlsx`` with 541,909 transactions from a
UK-based online gift retailer (Dec 2010 - Dec 2011). No records are synthesised.

The application's demo importer reads ``data/raw/online_retail_uci.csv``, so this
script also converts the XLSX to CSV (the conversion is a faithful row-for-row
export; no values are changed).
"""

from __future__ import annotations

import io
import sys
import urllib.request
import zipfile
from pathlib import Path

URL = "https://archive.ics.uci.edu/static/public/352/online+retail.zip"
EXPECTED_FILE = "Online Retail.xlsx"
CSV_FILE = "online_retail_uci.csv"


def ensure_csv(target_dir: Path, workbook: Path) -> int:
    """Export the workbook to the CSV filename used by the demo importer."""
    csv_target = target_dir / CSV_FILE
    if csv_target.exists() and csv_target.stat().st_size > 1_000_000:
        print(f"CSV already present: {csv_target} ({csv_target.stat().st_size:,} bytes)")
        return 0

    import pandas as pd

    print(f"Converting {workbook.name} to {csv_target.name} ...")
    frame = pd.read_excel(workbook)
    frame.to_csv(csv_target, index=False)
    print(f"Saved {csv_target} ({csv_target.stat().st_size:,} bytes, {len(frame):,} rows)")
    return 0


def main() -> int:
    target_dir = Path(__file__).resolve().parents[1] / "data" / "raw"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / EXPECTED_FILE
    if target.exists() and target.stat().st_size > 1_000_000:
        print(f"Workbook already present: {target} ({target.stat().st_size:,} bytes)")
        return ensure_csv(target_dir, target)

    print(f"Downloading {URL} ...")
    with urllib.request.urlopen(URL, timeout=180) as response:
        payload = response.read()
    print(f"Downloaded {len(payload):,} bytes")

    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        names = archive.namelist()
        print("Archive contents:", names)
        member = next((name for name in names if name.lower().endswith(".xlsx")), None)
        if member is None:
            print("No XLSX found in archive", file=sys.stderr)
            return 1
        data = archive.read(member)
    target.write_bytes(data)
    print(f"Saved {target} ({len(data):,} bytes)")
    return ensure_csv(target_dir, target)


if __name__ == "__main__":
    raise SystemExit(main())
