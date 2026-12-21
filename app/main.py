"""FastAPI application: REST API + dashboard + weekly scheduler."""

from __future__ import annotations

import logging
from uuid import uuid4
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException
from sqlalchemy.orm import Session

from app import weekly
from app.config import get_settings
from app.dashboard import router as dashboard_router
from app.db import get_db, init_db
from app.studio import router as studio_router
from app.pipeline.run_all import pipeline_lock, run_full_pipeline
from app.scheduler import start_scheduler

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

settings = get_settings()
_scheduler = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _scheduler
    if settings.restore_assessment and not settings.service_api_key:
        raise RuntimeError("Set SERVICE_API_KEY before hosting the assessment")
    init_db()
    if settings.restore_assessment:
        from app.db import SessionLocal
        with SessionLocal() as db:
            weekly.restore(db)
    _scheduler = start_scheduler()
    try:
        yield
    finally:
        if _scheduler is not None:
            _scheduler.shutdown(wait=False)


app = FastAPI(
    title="GEO Visibility Engine",
    description="Pilgrim GEO/AEO visibility engine — signals, share of voice, content.",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(dashboard_router)
app.include_router(studio_router)


@app.get("/health", tags=["ops"])
def health() -> dict:
    from app.monitor import last_weekly
    return {
        "archive": weekly.archive_state,
        "restored_commit": weekly.archive_sha,
        "weekly_revision": 2,
        "weekly": last_weekly(),
        "status": "ok",
        "openai_configured": settings.has_openai,
        "reddit_oauth_configured": settings.has_reddit_oauth,
        "live_sources": settings.enable_live_sources,
        "scheduler": _scheduler is not None,
    }


# Single-worker Render deployment. Only opaque IDs and public progress are stored.
_jobs = {}


def _background_run(job, scheduled=False, resume=False):
    from app import monitor
    from app.db import SessionLocal
    try:
        with SessionLocal() as db:
            if resume:
                job.update(stage="Retrying missing answers")
                result = weekly.resume(db)
            else:
                result = run_full_pipeline(db, lambda stage: job.update(stage=stage))
            monitor.record(db, result, scheduled=scheduled)
            sov = result["sov"]
            rows = list(sov["results"].values())
            job.update(status="done", stage="Complete", added=result["collect"]["new"],
                       fresh=sum(r["fresh"] for r in rows),
                       retained=sum(r["retained"] for r in rows),
                       expected=len(rows) * sov["questions"],
                       warning=bool(result["websites"].get("not_refreshed") or
                                    None in (result["collect"].get("enrichment") or {}).values()))
    except Exception:
        logger.exception("Manual pipeline failed")
        job.update(status="failed", stage="Run failed. Check Render logs.")
    finally:
        pipeline_lock.release()


@app.get("/run/{job_id}", tags=["ops"])
def progress(job_id: str):
    job = _jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Run expired or service restarted")
    return job.copy()


@app.post("/run", tags=["ops"])
def trigger_run(
    tasks: BackgroundTasks,
    background: bool = False,
    x_api_key: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict:
    """Run the full pipeline now (same work the weekly job does)."""
    if settings.service_api_key and x_api_key != settings.service_api_key:
        raise HTTPException(status_code=401, detail="invalid service api key")
    from app import monitor
    if not pipeline_lock.acquire(blocking=False):
        raise HTTPException(409, "Another pipeline is already running")
    if background:
        job_id = uuid4().hex
        if len(_jobs) >= 16:
            _jobs.pop(next(iter(_jobs)))
        job = _jobs[job_id] = dict(status="running", stage="Starting")
        tasks.add_task(_background_run, job)
        return {"id": job_id}
    try:
        result = run_full_pipeline(db)
        monitor.record(db, result)
        return result
    finally:
        pipeline_lock.release()


@app.post("/weekly", tags=["ops"])
def weekly_start(tasks: BackgroundTasks, x_workflow_token: str | None = Header(None)):
    from datetime import date
    from app.monitor import last_weekly
    weekly.authorize(x_workflow_token)
    if weekly.archive_state not in ("initial", "restored"):
        raise HTTPException(503, "Archive unavailable")
    if not pipeline_lock.acquire(blocking=False):
        raise HTTPException(409, "Pipeline busy")
    last = last_weekly() or {}
    same_day = last.get("day") == date.today().isoformat()
    resume = same_day and last.get("status") == "partial" and last.get("fresh",0) > 0
    if same_day and not resume:
        pipeline_lock.release()
        return {"status":"already measured"}
    job_id = uuid4().hex
    if len(_jobs) >= 16:
        _jobs.pop(next(iter(_jobs)))
    job = _jobs[job_id] = dict(status="running", stage="Starting")
    tasks.add_task(_background_run, job, True, resume)
    return {"id":job_id}


@app.get("/weekly/archive", tags=["ops"])
def weekly_archive(x_workflow_token: str | None = Header(None), db: Session = Depends(get_db)):
    weekly.authorize(x_workflow_token)
    if weekly.archive_state not in ("initial", "restored") or not pipeline_lock.acquire(blocking=False):
        raise HTTPException(409, "Archive unavailable")
    try:
        return weekly.archive(db)
    finally:
        pipeline_lock.release()
