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
