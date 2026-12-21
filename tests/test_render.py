from fastapi.testclient import TestClient
from app.main import app, settings
from app.assessment_seed import restore_empty
from app.db import SessionLocal


def test_fresh_assessment_service(monkeypatch):
    monkeypatch.setattr(settings, "restore_assessment", True)
    monkeypatch.setattr(settings, "service_api_key", "not-for-public-display")
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "service_api_key", settings.service_api_key)
    with TestClient(app) as c:
        snap = c.get("/api/snapshot").json()
        assert len(snap["answers"]) == 100
        assert len(snap["questions"]) == 62
        assert len(snap["drafts"]) == 3
        assert c.get("/api/assessment.pdf").content.startswith(b"%PDF")
        assert c.post("/run").status_code == 401
        assert c.get("/api/studio").status_code == 401
        page = c.get("/").text
        assert settings.service_api_key not in page
        assert 'id="studioKey"' in page
        with SessionLocal() as db:
            assert not restore_empty(db)


def test_background_progress_and_recovery(monkeypatch):
    from app.pipeline.run_all import pipeline_lock
    monkeypatch.setattr(settings, "service_api_key", "test")
    headers = {"X-API-Key": "test"}
    with TestClient(app) as c:
        path = "/run?background=true"
        assert c.post(path).status_code == 401
        with pipeline_lock:
            assert c.post(path, headers=headers).status_code == 409
        assert c.get("/run/unknown").status_code == 404
        def broken(*args):
            raise RuntimeError("private failure")
        with monkeypatch.context() as patch:
            patch.setattr("app.main.run_full_pipeline", broken)
            failed = c.post(path, headers=headers).json()["id"]
            state = c.get("/run/" + failed).json()
            assert state["status"] == "failed" and "private" not in str(state)
        job = c.post(path, headers=headers).json()["id"]
        state = c.get("/run/" + job).json()
        assert state["status"] == "done"
        assert state["fresh"] == state["expected"] > 0
        assert state["retained"] == 0
