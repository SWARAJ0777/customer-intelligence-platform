# Deploying on Vercel

The repository includes [`vercel.json`](vercel.json), which uses **Vercel
Services** (Beta) to deploy the FastAPI backend and the Vite frontend as one
project on one domain.

## How the routing works

| Request | Routed to | Notes |
|---|---|---|
| `/api/*` | `backend` service | The original path is preserved, matching the API router's `/api` prefix. |
| everything else | `frontend` service | A service-level rewrite serves `index.html` for client-side routes; static assets are served first. |

The backend service loads `app.main:app` from `backend/` and pins Python 3.12
through `backend/.python-version`.

## Deploy

1. Import the repository at <https://vercel.com/new>.
2. In the project's **Settings → Build and Deployment**, set **Framework
   Preset** to **Services**. Vercel only builds a `services` block when this
   preset is selected; otherwise the deployment fails or ignores `vercel.json`.
3. Add these environment variables for **Production** and **Preview**:

   | Variable | Value | Why |
   |---|---|---|
   | `APERTURE_AUTH_ENABLED` | `true` | Otherwise the API and UI are public. |
   | `APERTURE_TOKEN_SECRET` | a long random string | Signs session tokens. |
   | `APERTURE_ADMIN_PASSWORD` | a strong password | Password for the seeded `admin` user. |
   | `MPLCONFIGDIR` | `/tmp/matplotlib` | Writable Matplotlib cache. |

   Optional: `APERTURE_DATA_DIR=/tmp/aperture` (the app already defaults to this
   when it detects Vercel) and
   `APERTURE_CORS_ORIGINS=https://<project>.vercel.app`.

4. Deploy. The first request after idle may take longer while the Python
   function cold-starts.

## Troubleshooting

**`LAMBDA_SIZE_EXCEEDED` — total bundle exceeds 500 MB.** An earlier version
installed `pyarrow` for the Parquet dataset cache, pushing the Python function
to ~533 MB. The cache now uses compressed pickle (`dataset_*.pkl.gz`), so
`pyarrow` is no longer installed, and `vercel.json` excludes test/source files
from the function bundle. Pull the latest `main` and redeploy. If you add heavy
dependencies later, keep the bundle under 500 MB or enable the **Large
Functions** beta (up to 5 GB) in the project settings.

**Vercel ignores `services` or reports a missing output directory.** The
project's Framework Preset is not set to **Services** (see step 2 above).

**`/api/health` returns 404 but the UI loads.** The `/api` rewrite must come
before the catch-all rewrite. Keep the order in the included `vercel.json`.

## Serverless limits you must know

Vercel Functions are not a drop-in replacement for a persistent server for this
application:

- The deployment bundle is **read-only**; only `/tmp` is writable. `/tmp` is
  per-instance and **ephemeral**. The SQLite database, uploads, cleaned
  datasets, trained models, and generated reports are lost on cold start,
  scale-out, or redeploy.
- Request bodies are **4.5 MB** by default (20 MiB in a public beta with
  `VERCEL_SUPPORT_LARGE_REQUEST_BODY=1` and 4 GB functions). The full UCI file
  (46 MB CSV / 23 MB XLSX) cannot be uploaded through the UI.
- Function duration is capped at **300 s** on Hobby. Training on the full
  541,909-row dataset took ~51 s on a local machine and may exceed the limit on
  a serverless CPU.
- Python bundles are limited to **500 MB** on the standard path (5 GB through
  the Large Functions beta). The dependency set is trimmed to stay under the
  limit (`pyarrow` was removed and test files are excluded); see
  Troubleshooting if a future dependency pushes it over again.

## What works well on Vercel

- The dashboard/UI and API with a **small** dataset.
- Demos and previews where losing state on redeploy is acceptable.

Generate a smaller, genuine UCI subset (kept out of git by `data/raw/`):

```bash
python scripts/download_uci_data.py          # if the raw CSV is missing
python scripts/make_vercel_sample.py --rows 12000
```

Then upload `data/raw/online_retail_sample.csv` on the Datasets page. It is
real UCI data, just a subset, so cite the dataset as described in the README.

## What does not work well on Vercel

- Durable ingestion of the full 541,909-row export.
- Persisting trained models and reports across cold starts.
- Long training or bulk-assignment jobs.

For a durable deployment, use the provided `Dockerfile` / `docker-compose.yml`
on a host with a persistent disk (Render with a disk, Railway with a volume, or
an Oracle Cloud Always Free VM). To keep Vercel, move the database to Postgres
(`APERTURE_DATABASE_URL`, plus the `psycopg2` driver) and store model/report
artifacts in object storage; the current code expects a local filesystem for
artifacts.
