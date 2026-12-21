from datetime import date, datetime, timezone

from fastapi.testclient import TestClient

from app.constants import POOL_QUESTIONS
from app.db import SessionLocal
from app.main import app
from app.models import AiAnswer, AiRun, Signal, SignalGroupMap, QuestionGroup
from app.pipeline.opportunities import rank, topic


def add_answer(db, model, day, brands):
    run = AiRun(run_date=day, model=model, status="success")
    db.add(run)
    db.flush()
    db.add(AiAnswer(run_id=run.id, model=model, question="Does hard water cause hair fall?",
                    answer_text=" ".join(brands), brands_mentioned=brands))


def test_pool_coverage():
    assert all(topic(item["question"]) for item in POOL_QUESTIONS)
    assert topic("Which dandruff shampoo?") == "Dandruff shampoo"
    assert topic("Unrelated text") is None


def test_latest_run_and_missing_evidence(tmp_path):
    with SessionLocal() as db:
        add_answer(db, "offline-stub", "2026-03-01", ["Mamaearth"])
        db.commit()
        assert rank(db, tmp_path / "none") == []
        add_answer(db, "a", "2026-01-01", ["Mamaearth"])
        add_answer(db, "a", "2026-02-01", ["Pilgrim"])
        add_answer(db, "b", "2026-02-01", ["Mamaearth", "Plum"])
        db.commit()
    row, = TestClient(app).get("/api/opportunities").json()
    assert row["score"] == 20 and row["answers"] == 2
    assert row["competitor_points"] == row["gap_points"] == 10
    assert row["recency_points"] == row["search_points"] == 0


def test_caps_and_deduplication(tmp_path):
    path = tmp_path / "terms.csv"
    path.write_text("suggestion\nHard water\nhard WATER\n", encoding="utf8")
    with SessionLocal() as db:
        add_answer(db, "a", "2026-01-01", ["Plum"])
        db.add(QuestionGroup(group_id="hard", canonical_question="Hard water?"))
        db.flush()
        for i in range(5):
            signal = Signal(title="Hard water?", source="tavily", content_hash=str(i),
                            url=f"https://example.org/thread/{i // 2}",
                            created_utc=datetime(2025, 1, 1, tzinfo=timezone.utc))
            db.add(signal)
            db.flush()
            db.add(SignalGroupMap(signal_id=signal.id, group_id="hard"))
        db.commit()
        row, = rank(db, path, date(2026, 1, 1))
        assert (row["threads"], row["search_points"], row["recency_points"]) == (3, 4, 7.5)
        path.write_text("suggestion\n" + "".join(f"hard water {i}\n" for i in range(8)))
        assert rank(db, path, date(2025, 1, 1))[0]["score"] == 100
