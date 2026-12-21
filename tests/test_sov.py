"""Share of voice: fixed pool -> answers -> one row per brand, idempotent."""

from __future__ import annotations

from sqlalchemy import func, select

from app.constants import BRANDS
from app.db import SessionLocal
from app.exports import export_share_of_voice_csv
from app.models import AiAnswer, ShareOfVoice
from app.pipeline.sov import run_sov

MODEL = "offline-stub"  # deterministic adapter: no network, no key required


def test_sov_produces_one_row_per_brand() -> None:
    with SessionLocal() as db:
        run_sov(db, run_date="2026-12-19", models=[MODEL])
        rows = db.scalars(select(ShareOfVoice)).all()
        answers = db.scalar(select(func.count()).select_from(AiAnswer)) or 0

    assert len(rows) == len(BRANDS), "exactly one ShareOfVoice row per brand"
    assert {row.brand for row in rows} == set(BRANDS)
    assert all(row.total_questions > 0 for row in rows)
    assert answers == rows[0].total_questions, "one answer stored per pool question"


def test_sov_is_idempotent_per_day() -> None:
    with SessionLocal() as db:
        run_sov(db, run_date="2026-12-19", models=[MODEL])
        run_sov(db, run_date="2026-12-19", models=[MODEL])  # same-day re-run
        rows = db.scalar(select(func.count()).select_from(ShareOfVoice)) or 0
        answers = db.scalar(select(func.count()).select_from(AiAnswer)) or 0

    assert rows == len(BRANDS), "same-day re-run must replace, not duplicate"
    assert answers == 25, "answers must not accumulate across same-day re-runs"


def test_share_of_voice_csv_schema(tmp_path) -> None:
    with SessionLocal() as db:
        run_sov(db, run_date="2026-12-19", models=[MODEL])
        path = export_share_of_voice_csv(db, path=tmp_path / "sov.csv")

    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "run_date,model,brand,answers_mentioning,total_questions"
    assert len(lines) == 1 + len(BRANDS)


def test_provider_selection(monkeypatch):
    from app.config import get_settings
    from app.llm.registry import default_models, get_adapter, CompatibleAdapter

    settings = get_settings()
    monkeypatch.setattr(settings, "groq_api_key", "test")
    monkeypatch.setattr(settings, "gemini_api_key", "test")
    models = default_models()
    assert models == ["groq:" + settings.groq_model, "gemini:" + settings.gemini_model]
    assert all(isinstance(get_adapter(m), CompatibleAdapter) for m in models)


def test_failed_calls_are_excluded(monkeypatch):
    from app.llm.registry import OfflineStubAdapter

    def fail(self, question):
        raise RuntimeError("quota")

    monkeypatch.setattr(OfflineStubAdapter, "answer", fail)
    with SessionLocal() as db:
        result = run_sov(db, models=[MODEL])
        assert result["results"][MODEL]["total_questions"] == 0
        assert not db.scalars(select(ShareOfVoice)).all()


def test_retry_only_missing_and_keep_previous(monkeypatch):
    from collections import Counter
    from app.llm.registry import OfflineStubAdapter
    original = OfflineStubAdapter.answer
    calls = Counter()
    monkeypatch.setattr("app.pipeline.sov.time.sleep", lambda _: None)
    with SessionLocal() as db:
        run_sov(db, models=[MODEL])
        first, second = db.scalars(select(AiAnswer).order_by(AiAnswer.id)).fetchmany(2)
        previous = first.answer_text

        def intermittent(self, question):
            calls[question] += 1
            if question == first.question or (question == second.question and calls[question] == 1):
                raise RuntimeError("quota")
            return original(self, question)

        monkeypatch.setattr(OfflineStubAdapter, "answer", intermittent)
        result = run_sov(db, models=[MODEL])
        row = result["results"][MODEL]
        assert row["retained"] == 1 and row["fresh"] == result["questions"] - 1
        assert sum(calls.values()) == result["questions"] + 2
        assert first.answer_text == previous
        assert all(s.total_questions == result["questions"] for s in db.scalars(select(ShareOfVoice)))


def test_resume_only_requests_stale_answers(monkeypatch):
    from app.llm.registry import OfflineStubAdapter
    from app.models import PipelineRun
    from datetime import timedelta
    calls = []
    with SessionLocal() as db:
        run_sov(db, models=[MODEL])
        start = db.scalar(select(PipelineRun.started_at).where(PipelineRun.kind=="sov"))
        first = db.scalar(select(AiAnswer))
        first.created_at = start - timedelta(hours=1)
        db.commit()
        expected = first.question
        fn = OfflineStubAdapter.answer
        def trace(self, q):
            calls.append(q)
            return fn(self,q)
        monkeypatch.setattr(OfflineStubAdapter,"answer",trace)
        result = run_sov(db, models=[MODEL], resume_since=start)
        assert calls == [expected]
        assert result["results"][MODEL]["fresh"] == 25
