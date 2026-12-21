"""Run the real scheduler with an accelerated clock and offline input."""
from datetime import datetime, timezone
from queue import Queue

from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED
from sqlalchemy import func, select

from app import scheduler
from app.collectors import runner, seed
from app.db import SessionLocal
from app.models import Signal
from scripts.evaluate import evaluate


def test_saved_benchmark():
    assert "100/100 distinct nonblank answers" in evaluate()


def test_scheduled_incremental_collection(monkeypatch):
    rows = seed.fetch()
    feed = rows[:2]
    assert len(rows) >= 3
    monkeypatch.setattr(runner, "_sources", lambda: [("seed", lambda: list(feed))])
    monkeypatch.setattr(scheduler, "run_full_pipeline", runner.collect_all)
    monkeypatch.setattr(scheduler.monitor, "record", lambda *args, **kwargs: None)
    events = Queue()
    service = scheduler.start_scheduler()
    try:
        service.add_listener(events.put, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)
        for count in (2, 3, 3):
            feed[:] = rows[:count]
            service.modify_job("weekly-pipeline", next_run_time=datetime.now(timezone.utc))
            event = events.get(timeout=10)
            assert event.exception is None
            with SessionLocal() as db:
                assert db.scalar(select(func.count()).select_from(Signal)) == count
    finally:
        service.shutdown()


def test_metrics_and_review_page(monkeypatch):
    from app.assessment_seed import restore_empty
    from app.dashboard import snapshot, templates
    from app.evaluation import evaluate_snapshot
    from app.pipeline.brands import detect_brands
    with SessionLocal() as db:
        assert restore_empty(db)
        data = snapshot(db)
    ev = data["evaluation"]
    assert [m["count"] for m in ev["metrics"][:4]] == [50,45,34,11]
    assert ev["empty"] == 20 and len(ev["changes"]) == 5
    assert ev["metrics"][5]["count"] == 0
    assert ev["metrics"][7]["count"] == 3
    assert ev["references"] == 21
    assert len(ev["hosts"]) == 4
    assert 'id="evaluation"' in templates.get_template("dashboard.html").render(data=data, offline=True)
    assert detect_brands("A minimalist lifestyle. Try Minimalist serum with plum extract.") == ["Minimalist"]
    assert detect_brands("WOW’s onion shampoo or Derma-Co serum") == ["The Derma Co","WOW Skin Science"]
    assert detect_brands("a pilgrim journey with plum fruit") == []
    data["answers"] = []
    data["sov"].update(dates=[], models=[])
    assert evaluate_snapshot(data)["metrics"][1]["rate"] == "N/A"


def test_manual_run_does_not_overwrite_scheduled_result(monkeypatch):
    from app import monitor
    monkeypatch.setattr(monitor.get_settings(),"enable_email_reports",False)
    result = dict(run_date="2026-12-21",sov=dict(questions=25,models=["test"],
                  results={"test":dict(total_questions=25,fresh=24,retained=1)}))
    with SessionLocal() as db:
        monitor.record(db,result,scheduled=True)
        monitor.record(db,result)
    assert monitor.last_weekly() == dict(day="2026-12-21",status="partial",fresh=24,added=0)


def test_url_annotations_are_counted_once():
    from types import SimpleNamespace
    from app.llm.registry import answer_links
    link = "https://example.org/study"
    msg = SimpleNamespace(annotations=[
        dict(url_citation=dict(url=link)),
        SimpleNamespace(url_citation=SimpleNamespace(url=link)),
        dict(url_citation=dict(url="javascript:invalid")),
    ])
    assert answer_links(msg, "No visible link") == [link]
