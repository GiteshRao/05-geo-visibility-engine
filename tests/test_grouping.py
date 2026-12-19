"""Grouping: builds ranked question groups and exports the required CSV."""

from __future__ import annotations

from sqlalchemy import func, select

from app.collectors.runner import collect_all
from app.db import SessionLocal
from app.exports import export_questions_csv
from app.models import QuestionGroup, Signal
from app.pipeline.grouping import build_groups


def test_grouping_is_bounded_and_exportable(tmp_path) -> None:
    with SessionLocal() as db:
        collect_all(db)
        result = build_groups(db)
        signals = db.scalar(select(func.count()).select_from(Signal)) or 0
        groups = db.scalar(select(func.count()).select_from(QuestionGroup)) or 0

    assert signals > 0
    assert 0 < groups <= signals, "groups must be non-empty and not exceed signals"
    assert result["groups"] == groups

    with SessionLocal() as db:
        path = export_questions_csv(db, path=tmp_path / "questions.csv")

    header = path.read_text(encoding="utf-8").splitlines()[0]
    assert header == "group_id,question,mentions,latest_date,example_urls"


def test_grouping_is_idempotent() -> None:
    with SessionLocal() as db:
        collect_all(db)
        build_groups(db)
        first = db.scalar(select(func.count()).select_from(QuestionGroup)) or 0
        build_groups(db)  # rebuild
        second = db.scalar(select(func.count()).select_from(QuestionGroup)) or 0

    assert first > 0
    assert first == second, "re-running grouping must not duplicate groups"
