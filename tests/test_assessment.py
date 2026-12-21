from sqlalchemy import func, select

from app.collectors import runner
from app.collectors.base import RawSignal
from app.db import SessionLocal
from app.models import Signal, ShareOfVoice
from app.pipeline.sov import run_sov
from app.constants import BRANDS
from app import scheduler


def test_two_weeks_then_same_day_retry(monkeypatch):
    feed=[RawSignal(source="seed", external_id="1", title="Which shampoo should I use?")]
    monkeypatch.setattr(runner,"_sources",lambda:[("seed",lambda:feed)])
    with SessionLocal() as db:
        assert runner.collect_all(db)["new"]==1
        feed.append(RawSignal(source="seed",external_id="2",title="How do I compare oils?"))
        assert runner.collect_all(db)["new"]==1
        assert runner.collect_all(db)["new"]==0
        assert db.scalar(select(func.count()).select_from(Signal))==2
        for day in ["2026-12-07","2026-12-14","2026-12-14"]:
            run_sov(db,run_date=day,models=["offline-stub"])
        assert db.scalar(select(func.count()).select_from(ShareOfVoice))==2*len(BRANDS)


def test_weekly_trigger(monkeypatch):
    cfg=scheduler.get_settings()
    monkeypatch.setattr(cfg,"run_day_of_week","mon")
    monkeypatch.setattr(cfg,"run_hour_utc",2)
    job=scheduler.start_scheduler()
    try:
        trigger=job.get_job("weekly-pipeline").trigger
        from datetime import datetime, timezone
        now=datetime(2026,12,6,23,tzinfo=timezone.utc)
        assert trigger.get_next_fire_time(None,now)==datetime(2026,12,7,2,tzinfo=timezone.utc)
    finally:
        job.shutdown()
