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
        assert len(snap["questions"]) == 36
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


def test_automation_boundaries(monkeypatch):
    from app import weekly
    monkeypatch.setattr(weekly, "hosted", lambda: False)
    with TestClient(app) as c:
        assert c.post("/weekly").status_code == 403
        assert c.get("/weekly/archive").status_code == 403


def test_weekly_round_trip(monkeypatch):
    from app import weekly
    from app.db import Base,engine
    from app.dashboard import snapshot
    from types import SimpleNamespace
    from app import monitor
    with SessionLocal() as db:
        assert restore_empty(db)
        original = snapshot(db)
        payload = weekly.archive(db)
        assert "studio_drafts" not in payload["data"]
        assert not any("author" in row or "body" in row for row in payload["data"]["signals"])
        payload["history"] = {"2026-12-21":{"weekly":{"status":"complete","fresh":50},"warnings":[],"delivery":"Not sent"}}
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(weekly, "hosted", lambda: True)
    monkeypatch.setattr(weekly, "archive_state", "initial")
    monkeypatch.setattr(weekly, "archive_sha", None)
    def checkpoint(url, **kwargs):
        if "api.github.com" in url:
            response = {"sha":"a"*40}
        else:
            assert url.endswith("/" + "a"*40 + "/weekly.json")
            response = payload
        return SimpleNamespace(status_code=200,raise_for_status=lambda:None,json=lambda:response)
    monkeypatch.setattr(weekly.httpx, "get", checkpoint)
    with SessionLocal() as db:
        weekly.restore(db)
        assert weekly.archive_state == "restored"
        assert monitor.last_weekly()["fresh"] == 50
        assert snapshot(db)["answers"] == original["answers"]


def test_weekly_identity_restricted_to_this_workflow(monkeypatch):
    from types import SimpleNamespace
    import pytest
    from fastapi import HTTPException
    from app import weekly
    monkeypatch.setattr(weekly, "hosted", lambda: True)
    monkeypatch.setattr(weekly, "signing_keys", lambda: SimpleNamespace(
        get_signing_key_from_jwt=lambda token: SimpleNamespace(key="fixture")))
    claims = dict(repository=weekly.REPO, repository_id="1505187349",
                  workflow_ref=weekly.WORKFLOW, ref=weekly.REF, event_name="schedule")
    def decoded(*args, **kwargs):
        assert kwargs["audience"] == weekly.AUD and kwargs["issuer"] == weekly.ISSUER
        assert kwargs["algorithms"] == ["RS256"]
        return claims
    monkeypatch.setattr(weekly.jwt, "decode", decoded)
    weekly.authorize("test")
    for key in list(claims):
        with monkeypatch.context() as patch:
            patch.setitem(claims,key,"untrusted")
            with pytest.raises(HTTPException) as exc:
                weekly.authorize("test")
            assert exc.value.status_code == 403


def test_archive_missing_does_not_erase_submission(monkeypatch):
    from app import weekly
    import httpx
    from app.dashboard import snapshot
    monkeypatch.setattr(weekly, "hosted", lambda: True)
    monkeypatch.setattr(weekly, "archive_state", "initial")
    def fail(*args, **kw):
        raise httpx.ReadTimeout("offline")
    monkeypatch.setattr(weekly, "resolve_head", lambda: None)
    monkeypatch.setattr(weekly.httpx, "get", fail)
    with SessionLocal() as db:
        weekly.restore(db)
        assert weekly.archive_state == "unavailable"
        assert len(snapshot(db)["answers"]) == 100


def test_github_api_limit_uses_git_ref(monkeypatch):
    import httpx
    from app import weekly
    from types import SimpleNamespace
    def limited(*args,**kwargs):
        raise httpx.ReadTimeout("rate limited")
    monkeypatch.setattr(weekly.httpx,"get",limited)
    monkeypatch.setattr(weekly.subprocess,"run",lambda *a,**k: SimpleNamespace(
        stdout="b"*40+"\trefs/heads/codex/weekly-data\n"))
    assert weekly.resolve_head()=="b"*40
    monkeypatch.setattr(weekly.subprocess,"run",lambda *a,**k: SimpleNamespace(stdout=""))
    assert weekly.resolve_head() is None
