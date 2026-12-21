"""FastAPI application: REST API + dashboard + weekly scheduler."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException
from sqlalchemy.orm import Session

from app.config import get_settings
from app.dashboard import router as dashboard_router
from app.db import get_db, init_db
from app.studio import router as studio_router
from app.pipeline.run_all import run_full_pipeline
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
        from app.assessment_seed import restore_empty
        from app.db import SessionLocal
        with SessionLocal() as db:
            if restore_empty(db):
                logger.info("Restored recorded assessment into empty SQLite database")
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
    return {
        "status": "ok",
        "openai_configured": settings.has_openai,
        "reddit_oauth_configured": settings.has_reddit_oauth,
        "live_sources": settings.enable_live_sources,
        "scheduler": _scheduler is not None,
    }


@app.post("/run", tags=["ops"])
def trigger_run(
    x_api_key: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict:
    """Run the full pipeline now (same work the weekly job does)."""
    if settings.service_api_key and x_api_key != settings.service_api_key:
        raise HTTPException(status_code=401, detail="invalid service api key")
    from app import monitor
    result = run_full_pipeline(db)
    monitor.record(db, result)
    return result
