"""Read-only dashboard: JSON endpoints + one HTML page (Chart.js).

All figures come straight from the database, so the page always reflects the
latest scheduled or manual run.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.constants import BRANDS
from app.db import get_db
from app.models import (
    AiAnswer,
    AiRun,
    ContentDraft,
    PipelineRun,
    PoolQuestion,
    QuestionGroup,
    ShareOfVoice,
    Signal,
)

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


def _summary(db: Session) -> dict:
    last_run = db.scalar(
        select(PipelineRun).order_by(PipelineRun.started_at.desc()).limit(1)
    )
    return {
        "signals": db.scalar(select(func.count()).select_from(Signal)) or 0,
        "question_groups": db.scalar(select(func.count()).select_from(QuestionGroup)) or 0,
        "pool_questions": db.scalar(select(func.count()).select_from(PoolQuestion)) or 0,
        "ai_runs": db.scalar(select(func.count()).select_from(AiRun)) or 0,
        "drafts": db.scalar(select(func.count()).select_from(ContentDraft)) or 0,
        "last_run": last_run.finished_at.isoformat() if last_run and last_run.finished_at else None,
        "last_run_kind": last_run.kind if last_run else None,
    }


def _questions(db: Session, limit: int = 30) -> list[dict]:
    groups = db.scalars(
        select(QuestionGroup)
        .order_by(QuestionGroup.mentions.desc(), QuestionGroup.opportunity_score.desc())
        .limit(limit)
    ).all()
    return [
        {
            "group_id": group.group_id,
            "question": group.canonical_question,
            "mentions": group.mentions,
            "latest_date": group.latest_date.date().isoformat() if group.latest_date else None,
            "keywords": group.keywords or [],
        }
        for group in groups
    ]


def _sov(db: Session) -> dict:
    rows = db.scalars(
        select(ShareOfVoice).order_by(ShareOfVoice.run_date, ShareOfVoice.model)
    ).all()
    dates = sorted({row.run_date for row in rows})
    models = sorted({row.model for row in rows})
    return {
        "dates": dates,
        "models": models,
        "brands": list(BRANDS),
        "rows": [
            {
                "run_date": row.run_date,
                "model": row.model,
                "brand": row.brand,
                "answers_mentioning": row.answers_mentioning,
                "total_questions": row.total_questions,
                "share_pct": round(
                    (row.answers_mentioning / row.total_questions * 100)
                    if row.total_questions
                    else 0.0,
                    1,
                ),
            }
            for row in rows
        ],
    }


def _sources(db: Session, limit: int = 12) -> list[dict]:
    counts: Counter[str] = Counter()
    examples: dict[str, str] = {}
    for answer in db.scalars(select(AiAnswer)).all():
        for url in answer.citations or []:
            domain = urlparse(url).netloc or url
            counts[domain] += 1
            examples.setdefault(domain, url)
    return [
        {"domain": domain, "count": count, "example": examples[domain]}
        for domain, count in counts.most_common(limit)
    ]


def _drafts(db: Session, limit: int = 5) -> list[dict]:
    drafts = db.scalars(
        select(ContentDraft).order_by(ContentDraft.created_at.desc()).limit(limit)
    ).all()
    return [
        {
            "group_id": draft.group_id,
            "format": draft.format,
            "title": draft.title,
            "sources": draft.sources or [],
        }
        for draft in drafts
    ]


def snapshot(db: Session) -> dict:
    return {
        "summary": _summary(db),
        "questions": _questions(db),
        "sov": _sov(db),
        "sources": _sources(db),
        "drafts": _drafts(db),
    }


@router.get("/api/snapshot", tags=["dashboard"])
def api_snapshot(db: Session = Depends(get_db)) -> dict:
    return snapshot(db)


@router.get("/api/questions", tags=["dashboard"])
def api_questions(db: Session = Depends(get_db)) -> list[dict]:
    return _questions(db)


@router.get("/api/share-of-voice", tags=["dashboard"])
def api_sov(db: Session = Depends(get_db)) -> dict:
    return _sov(db)


@router.get("/api/sources", tags=["dashboard"])
def api_sources(db: Session = Depends(get_db)) -> list[dict]:
    return _sources(db)


@router.get("/api/drafts", tags=["dashboard"])
def api_drafts(db: Session = Depends(get_db)) -> list[dict]:
    return _drafts(db)


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "dashboard.html", {"data": snapshot(db)}
    )
