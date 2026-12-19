"""Content drafts: grounded in real threads, sanitised of medical claims."""

from __future__ import annotations

from sqlalchemy import select

from app.collectors.runner import collect_all
from app.db import SessionLocal
from app.exports import export_content_drafts
from app.models import ContentDraft
from app.pipeline.content import build_content_drafts, sanitize_medical_claims
from app.pipeline.grouping import build_groups

# Claims that must never survive into a publishable draft.
BANNED = ["cure", "guarantee", "clinically proven"]


def _force_offline(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "")
    from app.config import get_settings

    get_settings.cache_clear()


def test_sanitizer_softens_claims() -> None:
    text, changed = sanitize_medical_claims(
        "This product cures hair loss and guarantees regrowth."
    )
    assert changed is True
    low = text.lower()
    assert "cure" not in low
    assert "guarantee" not in low
    assert "regrow" not in low
    assert "not medical advice" in low, "a disclaimer must be appended"


def test_content_drafts_are_grounded_and_compliant(tmp_path, monkeypatch) -> None:
    _force_offline(monkeypatch)
    with SessionLocal() as db:
        collect_all(db)
        build_groups(db)
        result = build_content_drafts(db)
        drafts = db.scalars(select(ContentDraft)).all()
        paths = export_content_drafts(db, directory=tmp_path)

    assert result["drafts"] == 3
    assert len(drafts) == 3
    assert len(paths) == 3 and all(p.exists() for p in paths)

    for draft in drafts:
        low = draft.markdown.lower()
        for claim in BANNED:
            assert claim not in low, f"medical claim '{claim}' leaked into {draft.group_id}"
        assert "not medical advice" in low
        assert "reddit.com" in draft.markdown, "draft must cite real source threads"
