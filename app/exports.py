"""Exporters for the required artefacts under output/ (CSV + markdown)."""

from __future__ import annotations

import csv
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ContentDraft, QuestionGroup, ShareOfVoice, Signal, SignalGroupMap

OUTPUT_DIR = Path("output")
CONTENT_DIR = OUTPUT_DIR / "content"


def _example_urls(db: Session, group_id: str, limit: int = 3) -> list[str]:
    rows = (
        db.scalars(
            select(Signal.url)
            .join(SignalGroupMap, SignalGroupMap.signal_id == Signal.id)
            .where(SignalGroupMap.group_id == group_id, Signal.url.is_not(None))
            .order_by(Signal.created_utc.desc().nullslast(), Signal.score.desc(), Signal.id)
        )
        .all()
    )
    urls: list[str] = []
    for url in rows:
        if url and url not in urls:
            urls.append(url)
        if len(urls) >= limit:
            break
    return urls


def export_questions_csv(db: Session, path: Path | None = None, limit: int = 30) -> Path:
    path = path or (OUTPUT_DIR / "questions.csv")
    path.parent.mkdir(parents=True, exist_ok=True)

    groups = db.scalars(
        select(QuestionGroup)
        .order_by(QuestionGroup.mentions.desc(), QuestionGroup.opportunity_score.desc())
        .limit(limit)
    ).all()

    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["group_id", "question", "mentions", "latest_date", "example_urls"])
        for group in groups:
            latest = group.latest_date.date().isoformat() if group.latest_date else ""
            writer.writerow(
                [
                    group.group_id,
                    group.canonical_question,
                    group.mentions,
                    latest,
                    ";".join(_example_urls(db, group.group_id)),
                ]
            )
    return path


def measurement_rows(db: Session):
    """Show demo measurements only until the first real measurement."""
    rows = db.scalars(
        select(ShareOfVoice).order_by(
            ShareOfVoice.run_date, ShareOfVoice.model, ShareOfVoice.brand
        )
    ).all()

    return [row for row in rows if row.model != "offline-stub"] or rows


def export_share_of_voice_csv(db: Session, path: Path | None = None) -> Path:
    path = path or (OUTPUT_DIR / "share_of_voice.csv")
    path.parent.mkdir(parents=True, exist_ok=True)

    rows = measurement_rows(db)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["run_date", "model", "brand", "answers_mentioning", "total_questions"])
        for row in rows:
            writer.writerow(
                [row.run_date, row.model, row.brand, row.answers_mentioning, row.total_questions]
            )
    return path


def export_content_drafts(db: Session, directory: Path | None = None) -> list[Path]:
    directory = directory or CONTENT_DIR
    directory.mkdir(parents=True, exist_ok=True)

    drafts = db.scalars(select(ContentDraft).order_by(ContentDraft.created_at.desc())).all()
    written: list[Path] = []
    for index, draft in enumerate(drafts, start=1):
        slug = (draft.group_id or f"draft-{index}").replace("/", "-")
        path = directory / f"{index:02d}-{slug}.md"
        path.write_text(draft.markdown, encoding="utf-8")
        written.append(path)
    return written


def export_all(db: Session) -> dict[str, str]:
    from app.pipeline.opportunities import rank, export_ranking

    rows = rank(db, OUTPUT_DIR / "india_search.csv")
    export_ranking(rows, OUTPUT_DIR / "opportunities.csv")
    return {
        "opportunities": str(len(rows)),
        "questions.csv": str(export_questions_csv(db)),
        "share_of_voice.csv": str(export_share_of_voice_csv(db)),
        "content_drafts": str(len(export_content_drafts(db))),
    }
