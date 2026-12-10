# Aperture ML Architecture & Strategy Report

## 1. Strategy Comparison & Selection

| Criterion | Approach A: Reuse External Pretrained Weights | Approach B: Train One Custom Scratch Model | Approach C: Hybrid Modular Pipelines (**Selected**) |
|---|---|---|---|
| **Schema Adaptability** | Poor — fixed to source dataset columns | Moderate — requires retraining per schema | **High** — column mapping + `ColumnTransformer` + RFM abstraction |
| **Accuracy & Generalization** | Fails on domain/currency/cadence shifts | Strong within one domain, brittle across others | **Strong** — task-specific models trained per domain & validated on holdout |
| **Inference Latency & Bundle** | Heavy if external transformers/torch used | Compact if tabular | **Fast** (~ms inference, zero torch/LLM bloat, fits <500 MB Vercel limit) |
| **Licensing & Provenance** | Mixed/unclear weights & training data | Full control | **Full control** — MIT/BSD `scikit-learn` + CC BY 4.0 UCI datasets |
| **Maintainability** | Fragile external checkpoints | High maintenance if custom loops | **High** — standard `scikit-learn` pipelines + versioned `joblib` artifacts |

**Decision:** **Approach C (Hybrid)** is selected. We reuse `scikit-learn` algorithms (`KMeans`, `MiniBatchKMeans`, `GaussianMixture`, `AgglomerativeClustering`, `DBSCAN`, `LogisticRegression`, `Ridge`, `RandomForest`, `HistGradientBoosting`) and `permutation_importance` while training and evaluating task-specific pipelines on each validated dataset.

---

## 2. Dataset Inventory & Provenance

1. **UCI Online Retail (ID 352)** — [archive.ics.uci.edu/dataset/352/online+retail](https://archive.ics.uci.edu/dataset/352/online+retail)
   - License: **CC BY 4.0** · 541,909 transactions (Dec 2010 – Dec 2011) · UK online gift retailer.
   - Bundled subset for serverless demos: `backend/app/assets/online_retail_sample.csv` (12,000 rows).
2. **UCI Online Shoppers Purchasing Intention (ID 468)** — [archive.ics.uci.edu/dataset/468](https://archive.ics.uci.edu/dataset/468/online+shoppers+purchasing+intention+dataset)
   - License: **CC BY 4.0** · 12,330 sessions, 18 attributes, binary `Revenue` target.
3. **UCI Iranian Churn (ID 563)** — [archive.ics.uci.edu/dataset/563](https://archive.ics.uci.edu/dataset/563/iranian+churn)
   - License: **CC BY 4.0** · 3,150 customer records, 14 attributes, binary `Churn` target.

*Rule:* Datasets with incompatible schemas, populations, or target meanings are never merged; each is evaluated independently.

---

## 3. Modular ML Architecture

- **Automatic Task Understanding (`backend/app/services/intelligence.py`)**: Profiles schema, date span, customer coverage, and candidate targets; gates every task on statistical prerequisites.
- **Segmentation (`backend/app/services/ml.py`)**: Compares `KMeans`, `MiniBatchKMeans`, `GaussianMixture (GMM)`, `AgglomerativeClustering`, and `DBSCAN` using silhouette, Davies–Bouldin, Calinski–Harabasz, and ARI stability. `auto_ensure_model()` trains & activates a baseline model automatically upon dataset activation.
- **Predictive Analytics (`backend/app/services/predictive.py`)**:
  - **Temporal Churn & Purchase Propensity**: Strict temporal split (`order_date <= cutoff` features → `order_date > cutoff` outcome) with zero leakage; compares `LogisticRegression(class_weight="balanced")` baseline vs `RandomForestClassifier` vs `HistGradientBoostingClassifier` on a 60/20/20 split.
  - **Future-Spend CLV Regression**: Compares `Ridge` baseline vs `RandomForestRegressor` vs `HistGradientBoostingRegressor` (MAE, RMSE, R², residual stats).
  - **Supervised Target Classification**: Handles arbitrary uploaded binary target columns with `ColumnTransformer` (`StandardScaler` + `OneHotEncoder`) and `permutation_importance` on the held-out test set.

---

## 4. Retraining & Benchmarking

Run the offline multi-dataset benchmark suite anytime:
```bash
python scripts/train_benchmarks.py
```
Results are written to `docs/BENCHMARKS.md`.
