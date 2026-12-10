"""FastAPI application entrypoint.

Run from the project root with::

    uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 --reload
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api.routes import router
from .config import PROJECT_ROOT, settings
from .core.cleaning import CleaningError
from .core.data_loader import ColumnMappingError, DataLoadError
from .db import init_db
from .services.jobs import JobCancelled
from .services.ml import ModelError

logger = logging.getLogger(settings.app_name)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    logger.info("%s started; data directory: %s", settings.app_name, settings.data_dir)
    yield


app = FastAPI(
    title=settings.app_name,
    description="AI-powered customer segmentation and business intelligence API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.exception_handler(LookupError)
@app.exception_handler(FileNotFoundError)
async def not_found_handler(_request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(ValueError)
async def value_error_handler(_request: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(PermissionError)
async def permission_handler(_request: Request, exc: PermissionError) -> JSONResponse:
    return JSONResponse(status_code=403, content={"detail": str(exc)})


@app.exception_handler(DataLoadError)
@app.exception_handler(ColumnMappingError)
@app.exception_handler(CleaningError)
@app.exception_handler(ModelError)
@app.exception_handler(JobCancelled)
async def domain_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(Exception)
async def unexpected_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    # Internal details are logged server-side only; clients never see stacks.
    logger.exception("Unhandled request error")
    return JSONResponse(status_code=500, content={"detail": "An internal error occurred. Please try again."})


frontend_dist = PROJECT_ROOT / "frontend" / "dist"
index_file = frontend_dist / "index.html"
assets_dir = frontend_dist / "assets"
if assets_dir.is_dir():
    app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")


@app.get("/{spa_path:path}", include_in_schema=False)
def spa_fallback(spa_path: str):
    """Serve the SPA shell for client-side routes such as /datasets.

    If the frontend has not been built, return an actionable 503 instead of
    failing with an opaque 500 from FileResponse.
    """
    if spa_path == "api" or spa_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Endpoint not found.")
    if not index_file.exists():
        return JSONResponse(
            status_code=503,
            content={
                "detail": (
                    "Frontend build not found. Run `npm install && npm run build` "
                    "in the frontend directory, or use the Vite dev server on port 5173."
                )
            },
        )
    return FileResponse(index_file)
