# Multi-Dataset ML Benchmarks (Real UCI Datasets)

Generated automatically by `scripts/train_benchmarks.py` using strict 60/20/20 stratified/temporal splits.

## 1. UCI Online Retail (ID 352, CC BY 4.0) — `online_retail_uci.csv`
- Customers in observation window: **3,236** (cutoff `2011-08-07`)
- **Purchase Propensity / Churn**: Selected `logistic_regression_baseline` | Test ROC-AUC **0.7295** (Baseline `0.7295`) | Test PR-AUC **0.8239** | F1 **0.6946** | Brier **0.2108**
- **Future-Spend CLV**: Selected `ridge_baseline` | Test MAE **671.5** (Baseline `671.5`) | Test RMSE **2615.7** | R² **0.8141**

## 2. UCI Online Shoppers Purchasing Intention (ID 468, CC BY 4.0)
- Rows after deduplication: **12,205** (125 exact duplicates removed) | Positive rate: **15.7%**
- Selected `hist_gradient_boosting` | Test ROC-AUC **0.9325** (Baseline `0.9114`) | Test PR-AUC **0.7423** | F1 **0.6602** | Brier **0.0938**
- Top features: PageValues (0.3333), Month (0.0613), ExitRates (0.0206), ProductRelated_Duration (0.0061)

## 3. UCI Iranian Churn (ID 563, CC BY 4.0)
- Rows after deduplication: **2,850** (300 exact duplicates removed) | Churn rate: **15.6%**
- Selected `hist_gradient_boosting` | Test ROC-AUC **0.9835** (Baseline `0.9263`) | Test PR-AUC **0.9391** | F1 **0.8497** | Brier **0.0402**
- Top features: Frequency of use (0.0766), Complains (0.0558), Seconds of Use (0.0396), Call  Failure (0.0318)
