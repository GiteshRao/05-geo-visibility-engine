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
