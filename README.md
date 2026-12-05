# Aperture — Customer Segmentation & Business Intelligence

A full-stack, AI-assisted customer intelligence platform built on **real retail
transaction data**. It ingests raw sales exports, cleans and validates them,
engineers customer-level RFM/behavioural features, trains and evaluates
clustering models, assigns new customers to segments, and presents the results
through dashboards, lifecycle analysis, rule-based recommendations, what-if
simulation, monitoring and exportable reports.

The application is intentionally transparent: every headline number is computed
from the active cleaned dataset at request time, exclusions are counted and
reported, model selection metrics are stored, and clustering output is described
as geometry rather than a calibrated probability.

---

## Verified results (real UCI data, not a demo mock)

The platform was verified end to end against the **UCI Machine Learning
Repository "Online Retail"** dataset (dataset 352, CC BY 4.0).

| Metric | Value |
|---|---|
| Raw transaction rows imported | **541,909** |
| Rows after cleaning and required-field filters | **397,924** |
| Customers | **4,339** |
| Orders | **18,536** |
| Revenue in cleaned data | **8,911,407.90** |
| Date range | 2010-12-01 → 2011-12-09 |
| Cancellations excluded | 9,288 |
| Duplicate rows detected (retained by default) | 5,338 |
| Active model | K-Means, `v20261204044447-kmea` |
| Customers / features trained on | 4,339 / 8 |
| Selected clusters | 2 |
| Silhouette (sample) | 0.3809 |
| Davies–Bouldin | 1.0453 |
| Calinski–Harabasz | 3305.70 |
| Training time (local machine) | 50.62 s |

Dataset source and citation:
<https://archive.ics.uci.edu/dataset/352/online+retail> — Daqing Chen,
Saidain S. (2015). *Online Retail*. UCI Machine Learning Repository.
Licensed CC BY 4.0.

> The candidate search selected `k=2` for this dataset, feature set and scoring
> configuration. That is an empirical outcome of this data, not a claim that a
> business only has two segments. `k` is configurable (2–10) and all candidate
> metrics are persisted with the model.

The automated test suite uses a small deterministic synthetic fixture (clearly
labelled as test data) so tests do not touch the real database. When the genuine
UCI CSV is present, an additional integration test imports and cleans the full
541,909-row file and asserts the totals above; it is skipped automatically when
the CSV is absent. Real-data verification is also available via
`scripts/verify_backend.py`.

---

## Feature coverage

| Area | Implementation |
|---|---|
| Dataset upload & mapping | CSV/XLSX/XLS, delimiter/encoding detection, automatic column mapping, manual override, duplicate-file detection by SHA-256 |
| Validation & cleaning | Required-field validation, type coercion, date parsing, negative/return handling, cancellation exclusion, duplicate detection and transparent retention notes, quality report |
| Feature engineering | Recency, frequency, monetary value, AOV, total quantity, lifetime, purchase consistency, return rate, product/category/region diversity where available |
| Clustering | K-Means, MiniBatch K-Means, Agglomerative, DBSCAN; configurable `k`; composite model selection using silhouette, Davies–Bouldin, Calinski–Harabasz and stability |
| Evaluation & registry | Candidate metrics stored, model versioning, candidate → active approval flow, joblib persistence, feature contribution, distance percentiles |
| Assignment | Single-customer classification and CSV/XLSX bulk assignment, OOD detection, quality bands, abstention guidance, downloadable results |
| Segment understanding | Automatic labels, editable business labels, profiles/medians, size and revenue, feature comparisons |
| Dashboards | KPIs, revenue trend, segment distribution, category/region/product revenue, recency/frequency/monetary distributions, concentration, segment spend |
| Lifecycle | Acquisition by month, cohort retention, repeat-purchase summary, frequency buckets, inactivity/churn indicator, observed lifetime |
| Insights | Rule-based, evidence-backed observations and recommended actions (descriptive, not causal) |
| Simulation | Frequency, AOV and retention uplift with budget allocation; explicit assumptions and a hypothetical-scenario disclaimer |
| Monitoring | Population Stability Index by feature, segment-share shift, OOD share, warnings |
| Reports | CSV, XLSX and PDF exports with dataset/model context and methodology notes |
| Security & privacy | Optional bearer-token auth, bcrypt password hashing, admin/analyst/viewer roles, owner attribution on uploads, upload validation, path-traversal protection, enforced customer pseudonymisation in exports |
| Operations | Background jobs with progress/cancel, health endpoint, runtime/benchmark endpoint, structured error handling, Docker image |

---

## Architecture

```
React + TypeScript + Tailwind (Vite)
              │  /api (bearer token when auth is enabled)
              ▼
        FastAPI application
   ┌──────────┼───────────────┬──────────────┐
   │          │               │              │
Ingestion   Analytics      ML services    Reports/jobs
+Pandas     +Pandas/NumPy  +scikit-learn  +openpyxl/ReportLab
   │          │               │              │
   └──────────┴───────┬───────┴──────────────┘
                      ▼
         SQLAlchemy ORM → SQLite (default)
                        or PostgreSQL (production)
                      +
         Parquet cleaned data · joblib models · report files
```

### Stack choices

- **FastAPI + Pydantic** — typed request/response contracts, automatic OpenAPI,
  straightforward dependency injection for sessions and auth.
- **Pandas / NumPy** — the workload is columnar aggregation and feature
  engineering over transaction tables; Pandas is the right tool at this scale.
- **scikit-learn** — mature implementations of K-Means, MiniBatch K-Means,
  Agglomerative, DBSCAN and the clustering metrics used for selection.
- **SQLAlchemy** — one schema and query layer for SQLite and PostgreSQL.
- **SQLite by default, PostgreSQL supported** — SQLite makes the project run
  with zero external services. Set `APERTURE_DATABASE_URL` to a PostgreSQL URL
  for a shared deployment. The same ORM models and queries are used.
- **In-process thread pool for jobs (no Redis/RQ)** — deliberately chosen for a
  single-process deployment. Training and reporting jobs are visible through
  `/api/jobs`, support progress and cancellation. If you scale to multiple API
  processes, move jobs to a shared queue; this is documented as a limitation.
- **React Router + Recharts + Tailwind** — a compact SPA with accessible
  navigation and responsive charts, built to static assets and served by FastAPI
  in production.

---

## Quick start (local)

### Prerequisites

- Python 3.11+ (verified on 3.14.6)
- Node.js 18+ (verified with Node 20 toolchain)
- The genuine UCI dataset is already at `data/raw/online_retail_uci.csv`. To
  re-download it, run `python scripts/download_uci_data.py`.

### 1. Backend

```bash
cd customer-intelligence-platform
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

OpenAPI docs: <http://127.0.0.1:8000/docs> · health: `/api/health`.

### 2. Frontend (development)

```bash
cd customer-intelligence-platform/frontend
npm install
npm run dev
```

Vite serves on <http://localhost:5173> and proxies `/api` to
`http://127.0.0.1:8000`.

### 3. Production-style build

```bash
cd customer-intelligence-platform/frontend
npm run build
```

FastAPI automatically serves `frontend/dist` and falls back to the SPA shell for
client-side routes, so the whole application is available at
<http://127.0.0.1:8000>.

### 4. Load and verify the real dataset

Use the UI (**Datasets → Import UCI demo dataset**) or run the end-to-end
verification script:

```bash
python scripts/verify_backend.py
```

The script imports the genuine CSV, cleans it, trains a model if none is
active, activates it, and exercises dashboard, classification, monitoring,
lifecycle, insights, simulation and report generation.

---

## Tests

Backend tests use an isolated temporary SQLite database and a deterministic
synthetic fixture, so they never modify your real data. The suite also contains
an auth/role flow test and a genuine-UCI integration test that runs only when
`data/raw/online_retail_uci.csv` exists:

```bash
cd customer-intelligence-platform
pip install -r backend/requirements-dev.txt
python -m pytest backend -q
```

Frontend unit tests:

```bash
cd customer-intelligence-platform/frontend
npm test
```

Current status: **32 backend tests passing, 1 skipped; 11 frontend tests passing**
on the verified environment (see `backend/tests/` and `frontend/src/`). The one
skip is the Docker CLI check, which runs automatically where Docker is installed.
A GitHub Actions workflow at `.github/workflows/ci.yml` runs both suites and the
frontend production build on every push and pull request. A separate
`.github/workflows/real-data.yml` downloads the genuine UCI file and runs the
real-data integration test on demand and weekly.

The tests cover health/error contracts, bearer-token login and role enforcement,
ingestion and mapping, cleaning and quality accounting, dashboard filters,
training via the job API, model activation and profiles, single and bulk
assignment (including invalid rows), custom labels, pseudonymised exports,
lifecycle, insights, simulation, monitoring, all three report formats, packaging
structure and the genuine UCI dataset when available.

---

## Docker

The image builds the frontend and serves it from FastAPI. Compose adds
PostgreSQL and a persistent data volume:

```bash
cd customer-intelligence-platform
docker compose up --build
```

Then open <http://localhost:8000>. Uploads, cleaned Parquet files, models and
reports persist in `./data`. Make sure the genuine CSV exists at
`data/raw/online_retail_uci.csv` (run `python scripts/download_uci_data.py` if
needed) so the demo import works inside the container.

To use SQLite in Docker instead, remove the `db` service and the
`APERTURE_DATABASE_URL` variable from `docker-compose.yml`.

Enable authentication for any shared deployment by setting
`APERTURE_AUTH_ENABLED=true` and changing `APERTURE_ADMIN_PASSWORD`. The default
local administrator is `admin` with password `admin123`; change it before
exposing the service.

## Deploy on Vercel

A `vercel.json` using Vercel **Services** (Beta) is included: `/api/*` is routed
to the FastAPI service and everything else to the Vite frontend, all on one
domain. See [`VERCEL.md`](VERCEL.md) for the environment variables and the
serverless limitations (ephemeral `/tmp`, 4.5 MB uploads, 300 s functions). For
the full pipeline with durable data and models, use the Docker/Compose
deployment above on a host with a persistent disk.

---

## Configuration

Copy `.env.example` to `.env` in the project root. All settings use the
`APERTURE_` prefix.

| Variable | Default | Purpose |
|---|---|---|
| `APERTURE_DATA_DIR` | `<project>/data` (`/tmp/aperture` on Vercel) | Uploads, cleaned data, models, reports |
| `APERTURE_DATABASE_URL` | SQLite in `data/` (`/tmp/aperture` on Vercel) | SQLAlchemy database URL |
| `APERTURE_AUTH_ENABLED` | `false` | Require bearer tokens |
| `APERTURE_TOKEN_SECRET` | placeholder | Token signing/secret material |
| `APERTURE_TOKEN_TTL_MINUTES` | `480` | Session lifetime |
| `APERTURE_ADMIN_USER` | `admin` | Seeded administrator username |
| `APERTURE_ADMIN_PASSWORD` | `admin123` | Seeded administrator password |
| `APERTURE_CORS_ORIGINS` | localhost origins | Allowed browser origins |
| `APERTURE_DEFAULT_CURRENCY` | `$` | Display currency |
| `APERTURE_INACTIVITY_DAYS` | `90` | Churn/inactivity window |
| `APERTURE_RANDOM_STATE` | `42` | Reproducibility seed |
| `APERTURE_MIN_CLUSTER_K` / `APERTURE_MAX_CLUSTER_K` | `2` / `10` | Clustering search bounds |

PostgreSQL example:

```env
APERTURE_DATABASE_URL=postgresql+psycopg2://aperture:aperture@localhost:5432/aperture
```

Install `backend/requirements-postgres.txt` in that case.

---

## API overview

All routes are under `/api`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health`, `/system/info`, `/system/benchmark` | Health, environment, reproducible workload benchmark |
| GET/POST | `/auth/status`, `/auth/login`, `/auth/me` | Optional authentication |
| GET/POST | `/users` | User administration (admin when auth is enabled) |
| GET/POST | `/datasets`, `/datasets/upload` | List and upload datasets |
| POST | `/datasets/demo/import` | Register the genuine UCI CSV |
| POST | `/datasets/{id}/clean`, `/activate` | Clean and activate a dataset |
| GET | `/datasets/{id}/preview`, `/quality`, `/options`, `/download` | Inspect and export |
| GET | `/analytics/dashboard`, `/analytics/customers`, `/analytics/filters`, `/analytics/features` | Dashboards and customer tables |
| POST | `/models/train` | Start a background training job |
| GET | `/models`, `/models/active`, `/models/{id}`, `/models/{id}/profiles` | Registry and profiles |
| POST | `/models/{id}/activate` | Approve and activate a model |
| GET/PUT | `/models/{id}/labels`, `/labels/{cluster_id}` | Read/update segment labels |
| POST | `/assignment/classify`, `/assignment/bulk` | Single and bulk assignment |
| GET | `/assignment/bulk/{token}/download` | Download bulk results |
| GET | `/lifecycle`, `/insights`, `/monitoring` | Lifecycle, insights, drift |
| POST | `/simulation` | What-if arithmetic scenario |
| POST/GET | `/reports/generate`, `/reports/download/{filename}` | Generate and download reports |
| GET/POST | `/jobs`, `/jobs/{id}`, `/jobs/{id}/cancel` | Background job control |
| GET/PUT | `/settings`, `/settings/{key}` | Application settings |

Interactive documentation is generated at `/docs`.

---

## Methodology notes

### Feature engineering

Customer-level features are computed from the cleaned transaction table:
`recency_days`, `frequency`, `monetary`, `aov`, `total_quantity`,
`lifetime_days`, `purchase_consistency`, `return_rate`, plus optional
`product_diversity`, `category_diversity` and `region_diversity` when those
columns exist. The reference date defaults to the latest observed transaction
date (or an explicitly configured reference date), and this is recorded with the
model.

### Preprocessing

Skewed non-negative features receive a signed `log1p` transform, followed by
standardisation. The transformer is fitted once and persisted with the model, so
training and assignment use exactly the same transformation.

### Model selection

Every candidate (algorithm × `k`) is scored with a composite of normalised
silhouette, Davies–Bouldin, Calinski–Harabasz and stability (adjusted Rand index
against a second fit). Candidates with fewer than two clusters or excessive
noise are rejected. The winning configuration is refitted on all customers; all
candidate metrics are stored for audit. The selected model is saved as a
**candidate** and must be explicitly activated.

### Assignment and out-of-distribution handling

New customers are transformed with the stored preprocessor and assigned by the
stored estimator. The API reports:

- distance to the assigned centroid,
- the margin over the runner-up centroid,
- a distance-percentile band,
- a quality band (high/medium/low),
- OOD flags from an Isolation Forest plus 1–99% feature bounds,
- an abstention recommendation for severe cases.

These are geometric diagnostics. **No calibrated probability is produced**, and
recommendations are rule-based hypotheses, not causal estimates. This is stated
in API responses and in the UI.

### Cleaning and exclusions

Cancellations (order IDs beginning with `C`) and rows without a customer
identifier are excluded from the analytical table by default, with counts
reported. Exact duplicates are detected and **retained by default**, because
without a stable line-item identifier identical repeated purchases can be
legitimate; the UI explains this. All exclusion counts are stored in the
dataset quality report.

---

## Security and privacy

- Authentication is opt-in (`APERTURE_AUTH_ENABLED`). When enabled, all API
  routes except health/login require a bearer token.
- Uploaded datasets record the owning user for attribution. This is **not a
  tenant-isolation boundary**: a single deployment assumes one trusted team
  sharing one active dataset. For untrusted multi-tenant use, add owner filters
  to every read path and activate PostgreSQL row-level security.
- Passwords are hashed with bcrypt; tokens are random opaque values with an
  expiry.
- Roles: `admin`, `analyst`, `viewer`. Destructive endpoints require admin.
- Uploads are validated by extension, size, structure and content type;
  nothing is executed. Report filenames are validated against path traversal.
- The app makes no outbound network calls during analysis. The only external
  step is the optional dataset download script.
- Customer identifiers are treated as IDs, not personal data. When
  `pseudonymise_customers` is enabled, customer IDs in reports and bulk
  assignment exports are replaced with stable, salted SHA-256 tokens
  (`cust_…`) so the files remain joinable without exposing the source ID.
  Review your own regulatory obligations before uploading personal data.
- Internal exceptions are logged server-side and returned to clients as a
  generic message.

---

## Performance

`GET /api/system/benchmark` times a reproducible synthetic workload (100,000
rows aggregated to 5,000 customers and K-Means on a 2,000-row sample). It is
explicitly labelled as a hardware characterisation, not a business result.

On the verified machine (Windows 11, 16 logical CPUs, 15.69 GB RAM, Python
3.14.6, pandas 3.0.3, NumPy 2.5.1, scikit-learn 1.9.0, SQLite 3.50.4):

- Full UCI import + cleaning: reported in the dataset quality report.
- K-Means training on 4,339 customers × 8 features: **50.62 s**.
- Frontend: the shell (React, router, icons, shared code) is ~267 kB
  uncompressed / ~89 kB gzip. Pages are route-split, and the Recharts chart
  bundle (~447 kB) loads only when a chart page is opened.

Cleaned data is stored as Parquet and customer assignments are persisted for
fast dashboard filtering. For larger datasets, the first scaling step is to move
jobs to a shared queue and run the API with PostgreSQL.

---

## Project layout

```
customer-intelligence-platform/
├── backend/
│   ├── app/
│   │   ├── api/routes.py          REST surface
│   │   ├── core/                  loader, cleaning, core analytics, constants
│   │   ├── services/              datasets, features, ml, assignment, analytics,
│   │   │                          lifecycle, insights, simulation, monitoring,
│   │   │                          reports, jobs, system
│   │   ├── config.py              env-driven settings
│   │   ├── db.py                  SQLAlchemy engine/session
│   │   ├── models.py              ORM schema
│   │   ├── schemas.py             Pydantic contracts
│   │   ├── security.py            auth, hashing, roles
│   │   └── main.py                FastAPI app, errors, SPA serving
│   ├── tests/                     pytest suite + isolated fixtures
│   ├── requirements*.txt
│   └── pytest.ini
├── frontend/
│   ├── src/pages/                 Overview, Datasets, Quality, Customers,
│   │                              Segmentation, Classify, Bulk, Lifecycle,
│   │                              Insights, Simulation, Models, Reports, Settings
│   ├── src/components/            layout, filters, UI primitives
│   ├── src/lib/                   API client, hooks, filters, formatting
│   └── package.json
├── data/                          raw, uploads, cleaned, models, reports, SQLite
├── scripts/                       dataset download, live check, end-to-end verify
├── Dockerfile
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Honest limitations

- The verified UCI run selected **2 clusters**. Different data, features or `k`
  ranges will select different configurations; inspect the stored candidate
  metrics rather than assuming a fixed number of segments.
- Clustering is unsupervised. Assignments are not predictions with calibrated
  probabilities, and segment labels are human-editable business labels.
- Insights and recommendations are rule-based and descriptive; the simulation is
  arithmetic under stated assumptions. Neither is causal or a forecast.
- Background jobs run in-process. This is suitable for the documented
  single-process deployment; multi-process deployments need a shared queue.
- SQLite is the default for zero-setup local use. PostgreSQL is supported and is
  the right choice for concurrent production use.
- The PDF report embeds two static charts (revenue by segment and monthly
  revenue trend) plus tables and methodology text. The charts are images, not
  interactive.
- The synthetic fixture exists only for deterministic automated tests. All
  business-facing verification uses the genuine UCI dataset.
- Docker and Compose files are provided, but Docker was not installed in the
  verification environment, so the image was not built there. The equivalent
  native install, test, production build and live-server flows were executed.
  A packaging test always checks the file structure, and when the Docker CLI is
  present it also validates Compose with `docker compose config`.
- The end-to-end real-data script was rerun after the final fixes and completed
  successfully in 115.6 s on the verified machine.

---

## Attribution

- Dataset: Chen, D. (2015). *Online Retail*. UCI Machine Learning Repository.
  <https://doi.org/10.24432/C5BW33> — CC BY 4.0.
- Built with FastAPI, Pandas, NumPy, scikit-learn, SQLAlchemy, React, Vite,
  Tailwind CSS and Recharts.
