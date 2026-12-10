"""In-process background job runner with progress and cancellation.

A thread pool is used deliberately: the supported deployment is single-process
(SQLite or one PostgreSQL-connected API instance). Redis/RQ is unnecessary at
this scale and would add an operational dependency without benefit.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import Job
from .utils import jsonable

logger = logging.getLogger(__name__)
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="aperture-job")
_cancel_events: dict[str, threading.Event] = {}


class JobCancelled(Exception):
    pass


def start_job(db: Session, kind: str, payload: dict[str, Any], runner: Callable, owner_id: int | None = None) -> dict[str, Any]:
    job_id = uuid.uuid4().hex
    row = Job(
        id=job_id, kind=kind, status="queued", progress=0,
        payload_json=json.dumps(jsonable(payload)), owner_id=owner_id,
    )
    db.add(row)
    db.commit()
    _cancel_events[job_id] = threading.Event()
    serialised = jsonable(payload)
    if os.environ.get("VERCEL"):
        # Serverless functions freeze background threads after returning a response;
        # execute synchronously so training completes before the invocation ends.
        _worker(job_id, runner, serialised)
        db.refresh(row)
        return {"job_id": job_id, "status": row.status, "kind": kind}
    _executor.submit(_worker, job_id, runner, serialised)
    return {"job_id": job_id, "status": "queued", "kind": kind}


def _worker(job_id: str, runner: Callable, payload: dict[str, Any]) -> None:
    session: Session = SessionLocal()
    event = _cancel_events.get(job_id)
    try:
        row = session.get(Job, job_id)
        if row is None:
            return
        row.status = "running"
        row.message = "Started"
        session.commit()

        def progress(pct: int, message: str) -> None:
            if event is not None and event.is_set():
                raise JobCancelled("Cancelled by user")
            current = session.get(Job, job_id)
            if current is not None:
                current.progress = max(0, min(100, int(pct)))
                current.message = str(message)[:500]
                session.commit()

        result = runner(session, payload, progress)
        current = session.get(Job, job_id)
        if current is not None:
            current.status = "succeeded"
            current.progress = 100
            current.message = "Completed"
            current.result_json = json.dumps(jsonable(result))
            session.commit()
    except JobCancelled as exc:
        current = session.get(Job, job_id)
        if current is not None:
            current.status = "cancelled"
            current.message = str(exc)
            session.commit()
    except Exception as exc:
        logger.exception("Job %s failed", job_id)
        current = session.get(Job, job_id)
        if current is not None:
            current.status = "failed"
            current.error = str(exc)[:2000]
            current.message = "Failed"
            session.commit()
    finally:
        session.close()
        _cancel_events.pop(job_id, None)


def cancel_job(db: Session, job_id: str) -> bool:
    row = db.get(Job, job_id)
    if row is None:
        raise LookupError("Job not found.")
    if row.status in {"succeeded", "failed", "cancelled"}:
        return False
    event = _cancel_events.get(job_id)
    if event is not None:
        event.set()
    row.status = "cancelled"
    row.message = "Cancellation requested"
    db.commit()
    return True


def job_status(db: Session, job_id: str) -> dict[str, Any]:
    row = db.get(Job, job_id)
    if row is None:
        raise LookupError("Job not found.")
    return {
        "job_id": row.id, "kind": row.kind, "status": row.status, "progress": row.progress,
        "message": row.message, "error": row.error,
        "result": json.loads(row.result_json) if row.result_json else {},
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def list_jobs(db: Session, limit: int = 30) -> list[dict[str, Any]]:
    rows = db.query(Job).order_by(Job.created_at.desc()).limit(min(int(limit), 100)).all()
    return [job_status(db, row.id) for row in rows]
