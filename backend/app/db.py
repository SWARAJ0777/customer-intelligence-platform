"""SQLAlchemy engine, session factory and database initialisation.

PostgreSQL is selected by setting APERTURE_DATABASE_URL, for example::

    postgresql+psycopg2://aperture:secret@localhost:5432/aperture

When no URL is supplied a local SQLite database is used so the application
runs without external services. The same ORM models and queries work on both.
"""

from __future__ import annotations

import logging
import os
import threading

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

logger = logging.getLogger(__name__)
_init_lock = threading.Lock()
_initialized = False


def _engine_kwargs() -> dict:
    if settings.database_url.startswith("sqlite"):
        return {"connect_args": {"check_same_thread": False}}
    return {"pool_pre_ping": True, "pool_recycle": 3600}


engine = create_engine(settings.database_url, **_engine_kwargs())

if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """FastAPI dependency yielding a scoped database session."""
    if not _initialized:
        init_db()
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def init_db() -> None:
    global _initialized
    with _init_lock:
        if _initialized:
            return
        # Models are imported here to avoid circular imports at module load time.
        from . import models  # noqa: F401

        Base.metadata.create_all(engine)
        from .services.system import seed_defaults

        seed_defaults()
        if os.environ.get("VERCEL"):
            try:
                with SessionLocal() as session:
                    if session.query(models.Dataset).count() == 0:
                        from .services.datasets import import_demo_dataset

                        import_demo_dataset(session)
            except Exception:
                logger.warning("Could not auto-seed bundled UCI dataset on startup", exc_info=True)
        _initialized = True
