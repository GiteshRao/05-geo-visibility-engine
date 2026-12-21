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


def test_real_measurement_hides_demo_data(monkeypatch):
    import csv
    from app.exports import export_share_of_voice_csv
    from app.pipeline import sov
    from app.llm.registry import OfflineStubAdapter

    with SessionLocal() as db:
        sov.run_sov(db, models=["offline-stub"])
        monkeypatch.setattr(sov, "get_adapter", OfflineStubAdapter)
        sov.run_sov(db, models=["test-model"])
        assert snapshot(db)["sov"]["models"] == ["test-model"]
        with export_share_of_voice_csv(db).open() as handle:
            assert {r["model"] for r in csv.DictReader(handle)} == {"test-model"}


def test_search_insights(tmp_path):
    (tmp_path / "india_search.csv").write_text(
        "search,type,suggestion,source_url\n"
        "baal jhadna kaise roke,related_questions,बाल?,\n"
        "hair growth serum India,related_searches,बाल?,\n", encoding="utf8")
    client = TestClient(app)
    data = client.get("/api/india").json()
    assert data["queries"] == 2 and data["unique"] == 1 and data["questions"] == 1
    assert "बाल?" in client.get("/").text


def test_answer_explorer_excludes_demo_and_keeps_exact_text():
    from app.models import AiAnswer, AiRun

    with SessionLocal() as db:
        for model in ("offline-stub", "gemini:test", "groq:test"):
            run = AiRun(run_date="2026-12-19", model=model)
            db.add(run)
            db.flush()
            db.add(AiAnswer(run_id=run.id, model=model, question="Which shampoo?",
                            answer_text="Pilgrim & Plum </script>", brands_mentioned=["Pilgrim", "Plum"],
                            citations=["https://example.com/article"]))
        db.commit()
    client = TestClient(app)
    rows = client.get("/api/answers").json()
    assert [row["model"] for row in rows] == ["gemini:test", "groq:test"]
    assert rows[0]["answer"] == "Pilgrim & Plum </script>"
    assert rows[0]["citations"] == ["https://example.com/article"]
    assert client.get("/api/snapshot").json()["answers"] == rows
    html = client.get("/").text
    assert "AI answer explorer" in html and "Pilgrim & Plum </script>" not in html
