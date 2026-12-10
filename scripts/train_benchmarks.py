"""Reproducible multi-dataset ML training & benchmark script on genuine UCI datasets.

Datasets (all CC BY 4.0, UCI Machine Learning Repository):
  1. Online Retail (ID 352) — Temporal Churn/Propensity, Future-Spend CLV, RFM Clustering
  2. Online Shoppers Purchasing Intention (ID 468) — Supervised Purchase Propensity
  3. Iranian Churn (ID 563) — Supervised Customer Churn Classification

Usage:
    python scripts/train_benchmarks.py
"""

from __future__ import annotations

import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.cleaning import Capabilities, clean_dataset  # noqa: E402
from app.core.data_loader import apply_column_mapping, detect_column_mapping  # noqa: E402
from app.services.features import build_customer_features  # noqa: E402
from app.services.predictive import train_and_evaluate_classifier, train_and_evaluate_regressor  # noqa: E402

RAW_DIR = ROOT / "data" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)


def _fetch_online_shoppers() -> pd.DataFrame:
    target = RAW_DIR / "online_shoppers_intention.csv"
    if not target.exists():
        url = "https://archive.ics.uci.edu/static/public/468/online+shoppers+purchasing+intention+dataset.zip"
        with urllib.request.urlopen(url, timeout=60) as resp:
            payload = resp.read()
        with zipfile.ZipFile(io.BytesIO(payload)) as zf:
            csv_name = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
            target.write_bytes(zf.read(csv_name))
    return pd.read_csv(target)


def _fetch_iranian_churn() -> pd.DataFrame:
    target = RAW_DIR / "iranian_churn.csv"
    if not target.exists():
        url = "https://archive.ics.uci.edu/static/public/563/data.csv"
        with urllib.request.urlopen(url, timeout=60) as resp:
            target.write_bytes(resp.read())
    return pd.read_csv(target)


def main() -> int:
    report: list[str] = [
        "# Multi-Dataset ML Benchmarks (Real UCI Datasets)",
        "",
        "Generated automatically by `scripts/train_benchmarks.py` using strict 60/20/20 stratified/temporal splits.",
        "",
    ]

    # 1. UCI Online Retail (ID 352)
    retail_path = RAW_DIR / "online_retail_uci.csv"
    if not retail_path.exists():
        retail_path = ROOT / "backend" / "app" / "assets" / "online_retail_sample.csv"
    raw_retail = pd.read_csv(retail_path, dtype=str)
    mapping = detect_column_mapping(list(raw_retail.columns))
    cleaned = clean_dataset(apply_column_mapping(raw_retail, mapping), mapping)
    frame = cleaned.data
    frame = frame[frame["customer"].notna() & frame["order_date"].notna()].copy()
    date_min, date_max = frame["order_date"].min(), frame["order_date"].max()
    cutoff = date_min + pd.Timedelta(days=int((date_max - date_min).days * 0.67))
    obs = frame[frame["order_date"] <= cutoff]
    fut = frame[frame["order_date"] > cutoff]
    obs_feat, _ = build_customer_features(obs, cleaned.capabilities, reference_date=cutoff)
    fut_spend = fut.groupby("customer")["sales"].sum().clip(lower=0.0)
    y_buy = obs_feat.index.to_series().isin(set(fut_spend.index)).astype(int)
    y_clv = obs_feat.index.to_series().map(fut_spend).fillna(0.0).astype(float)

    prop_res = train_and_evaluate_classifier(obs_feat, y_buy, seed=42)
    clv_res = train_and_evaluate_regressor(obs_feat, y_clv, seed=42)
    report += [
        f"## 1. UCI Online Retail (ID 352, CC BY 4.0) — `{retail_path.name}`",
        f"- Customers in observation window: **{len(obs_feat):,}** (cutoff `{cutoff.date()}`)",
        f"- **Purchase Propensity / Churn**: Selected `{prop_res['selected_model']}` | Test ROC-AUC **{prop_res['test_metrics']['roc_auc']}** (Baseline `{prop_res['baseline_test_metrics']['roc_auc']}`) | Test PR-AUC **{prop_res['test_metrics']['pr_auc']}** | F1 **{prop_res['test_metrics']['f1']}** | Brier **{prop_res['test_metrics']['brier_score']}**",
        f"- **Future-Spend CLV**: Selected `{clv_res['selected_model']}` | Test MAE **{clv_res['test_metrics']['mae']}** (Baseline `{clv_res['baseline_test_metrics']['mae']}`) | Test RMSE **{clv_res['test_metrics']['rmse']}** | R² **{clv_res['test_metrics']['r2']}**",
        "",
    ]

    # 2. UCI Online Shoppers Purchasing Intention (ID 468)
    try:
        shoppers = _fetch_online_shoppers()
        dups_s = int(shoppers.duplicated().sum())
        shoppers = shoppers.drop_duplicates().reset_index(drop=True)
        y_s = shoppers["Revenue"].astype(str).str.lower().isin({"true", "1"}).astype(int)
        X_s = shoppers.drop(columns=["Revenue"])
        res_s = train_and_evaluate_classifier(X_s, y_s, seed=42)
        report += [
            "## 2. UCI Online Shoppers Purchasing Intention (ID 468, CC BY 4.0)",
            f"- Rows after deduplication: **{len(shoppers):,}** ({dups_s} exact duplicates removed) | Positive rate: **{res_s['test_metrics']['positive_rate']:.1%}**",
            f"- Selected `{res_s['selected_model']}` | Test ROC-AUC **{res_s['test_metrics']['roc_auc']}** (Baseline `{res_s['baseline_test_metrics']['roc_auc']}`) | Test PR-AUC **{res_s['test_metrics']['pr_auc']}** | F1 **{res_s['test_metrics']['f1']}** | Brier **{res_s['test_metrics']['brier_score']}**",
            f"- Top features: {', '.join(f'{i['feature']} ({i['importance']})' for i in res_s['feature_importance'][:4])}",
            "",
        ]
    except Exception as exc:
        report += [f"## 2. UCI Online Shoppers (ID 468) — skipped ({exc})", ""]

    # 3. UCI Iranian Churn (ID 563)
    try:
        churn = _fetch_iranian_churn()
        dups_c = int(churn.duplicated().sum())
        churn = churn.drop_duplicates().reset_index(drop=True)
        y_c = churn["Churn"].astype(int)
        X_c = churn.drop(columns=["Churn"])
        res_c = train_and_evaluate_classifier(X_c, y_c, seed=42)
        report += [
            "## 3. UCI Iranian Churn (ID 563, CC BY 4.0)",
            f"- Rows after deduplication: **{len(churn):,}** ({dups_c} exact duplicates removed) | Churn rate: **{res_c['test_metrics']['positive_rate']:.1%}**",
            f"- Selected `{res_c['selected_model']}` | Test ROC-AUC **{res_c['test_metrics']['roc_auc']}** (Baseline `{res_c['baseline_test_metrics']['roc_auc']}`) | Test PR-AUC **{res_c['test_metrics']['pr_auc']}** | F1 **{res_c['test_metrics']['f1']}** | Brier **{res_c['test_metrics']['brier_score']}**",
            f"- Top features: {', '.join(f'{i['feature']} ({i['importance']})' for i in res_c['feature_importance'][:4])}",
            "",
        ]
    except Exception as exc:
        report += [f"## 3. UCI Iranian Churn (ID 563) — skipped ({exc})", ""]

    out_path = ROOT / "docs" / "BENCHMARKS.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
