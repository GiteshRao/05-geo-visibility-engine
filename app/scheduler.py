"""Weekly scheduler.

Runs the full pipeline once a week at RUN_DAY_OF_WEEK / RUN_HOUR_UTC (UTC). On
boot, if the database is empty, a one-shot run is queued a few seconds later so a
freshly deployed instance has data without blocking startup or the health check.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import func, select

from app import monitor
from app.config import get_settings
from app.db import SessionLocal
from app.models import Signal
from app.pipeline.run_all import pipeline_lock, run_full_pipeline

logger = logging.getLogger(__name__)


def _job(weekly=True) -> None:
    if not pipeline_lock.acquire(blocking=False):
        logger.info("Skipping scheduled run while pipeline is busy")
        return
    try:
        _scheduled_run(weekly)
    finally:
        pipeline_lock.release()


def _scheduled_run(weekly):
    with SessionLocal() as db:
        try:
            result = run_full_pipeline(db)
        except Exception:  # noqa: BLE001 - a failed run must not kill the scheduler
            logger.exception("scheduled pipeline run failed")
            db.rollback()
            result = {}
        monitor.record(db, result, scheduled=weekly)


def _is_empty() -> bool:
    with SessionLocal() as db:
        return (db.scalar(select(func.count()).select_from(Signal)) or 0) == 0


def start_scheduler() -> BackgroundScheduler:
    settings = get_settings()
    scheduler = BackgroundScheduler(timezone="UTC")
    from app.weekly import hosted
    if hosted():
        # GitHub Actions owns the clock on Render, including cold starts.
        scheduler.start()
        return scheduler
    scheduler.add_job(
        _job,
        "cron",
        day_of_week=settings.run_day_of_week,
        hour=settings.run_hour_utc,
        minute=0,
        id="weekly-pipeline",
        replace_existing=True,
    )

    if settings.run_on_startup and _is_empty():
        scheduler.add_job(
            _job,
            "date",
            run_date=datetime.now(timezone.utc) + timedelta(seconds=5),
            id="initial-pipeline",
            kwargs={"weekly": False},
        )
        logger.info("empty database: queued an initial pipeline run")

    scheduler.start()
    logger.info(
        "scheduler started: weekly on %s at %02d:00 UTC",
        settings.run_day_of_week,
        settings.run_hour_utc,
    )
    return scheduler
