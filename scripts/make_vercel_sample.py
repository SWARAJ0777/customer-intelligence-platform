"""Write a small, genuine subset of the UCI Online Retail CSV for Vercel demos.

Vercel Functions accept request bodies up to 4.5 MB by default, so the full
541,909-row export cannot be uploaded through the web UI. This script keeps a
random subset of complete invoices and writes it as a smaller CSV that can be
uploaded from the Datasets page.

The subset is real UCI Online Retail data (CC BY 4.0), not synthetic. Cite the
dataset as described in README.md.

Usage:
    python scripts/download_uci_data.py
    python scripts/make_vercel_sample.py --rows 12000
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "data" / "raw" / "online_retail_uci.csv"
DEFAULT_OUTPUT = ROOT / "data" / "raw" / "online_retail_sample.csv"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rows",
        type=int,
        default=12000,
        help="approximate number of transaction rows to keep",
    )
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if not args.source.exists():
        raise SystemExit(
            f"Source not found: {args.source}\nRun scripts/download_uci_data.py first."
        )
    if args.rows < 1:
        raise SystemExit("--rows must be a positive integer")

    frame = pd.read_csv(args.source)
    if len(frame) > args.rows and "InvoiceNo" in frame.columns:
        # Keep whole invoices so orders are not split across the subset.
        invoices = frame["InvoiceNo"].drop_duplicates()
        keep = max(1, round(len(invoices) * args.rows / len(frame)))
        chosen = invoices.sample(n=min(keep, len(invoices)), random_state=args.seed)
        frame = frame[frame["InvoiceNo"].isin(chosen)]
    elif len(frame) > args.rows:
        frame = frame.sample(n=args.rows, random_state=args.seed)

    if "InvoiceDate" in frame.columns:
        frame = frame.sort_values("InvoiceDate")
    frame = frame.reset_index(drop=True)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(args.output, index=False)

    size_mb = args.output.stat().st_size / (1024 * 1024)
    print(f"Wrote {len(frame):,} rows to {args.output} ({size_mb:.2f} MB)")
    if size_mb > 4.5:
        print(
            "Warning: this file exceeds Vercel's default 4.5 MB request-body "
            "limit; reduce --rows."
        )


if __name__ == "__main__":
    main()
