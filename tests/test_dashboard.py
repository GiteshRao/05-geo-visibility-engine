"""End-to-end: the full pipeline populates the dashboard and the API serves it."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.dashboard import snapshot
from app.db import SessionLocal
from app.main import app
from app.pipeline.run_all import run_full_pipeline


def test_full_pipeline_populates_snapshot() -> None:
    with SessionLocal() as db:
        run_full_pipeline(db)
        snap = snapshot(db)

    assert snap["summary"]["signals"] > 0
    assert snap["summary"]["question_groups"] > 0
    assert snap["summary"]["drafts"] == 3
    assert snap["questions"], "dashboard needs question groups"
    assert snap["sov"]["rows"], "dashboard needs share-of-voice rows"
    assert snap["sov"]["dates"], "share-of-voice needs at least one run date"


def test_api_endpoints() -> None:
    with TestClient(app) as client:
        assert client.get("/health").json()["status"] == "ok"
        with SessionLocal() as db:
            run_full_pipeline(db)
        assert client.get("/api/questions").json()
        assert client.get("/api/share-of-voice").json()["rows"]
        assert client.get("/api/drafts").json()
        assert client.get("/").status_code == 200
