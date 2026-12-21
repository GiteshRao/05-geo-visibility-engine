"""Dashboard for India search discovery, forum questions and AI measurements."""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response
from app.executive import assess
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.constants import BRANDS
from app import studio, monitor
from app.pipeline.citations import records, DOMAINS
from app.db import get_db
from app import exports
from app.collectors.discovery import TOPICS
from app.exports import measurement_rows, _example_urls
from app.models import (
    AiAnswer,
    AiRun,
    ContentDraft,
    PipelineRun,
    PoolQuestion,
    QuestionGroup,

    SignalGroupMap,
)

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


def _summary(db: Session) -> dict:
    last_run = db.scalar(
        select(PipelineRun).order_by(PipelineRun.started_at.desc(), PipelineRun.id.desc()).limit(1)
    )
    return {
        "signals": db.scalar(select(func.count()).select_from(SignalGroupMap)) or 0,
        "question_groups": db.scalar(select(func.count()).select_from(QuestionGroup)) or 0,
        "pool_questions": db.scalar(select(func.count()).select_from(PoolQuestion)) or 0,
        "ai_runs": db.scalar(select(func.count()).select_from(AiRun).where(AiRun.model != "offline-stub")) or 0,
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
            "urls": _example_urls(db, group.group_id),
            "keywords": group.keywords or [],
        }
        for group in groups
    ]


def _sov(db: Session) -> dict:
    rows = measurement_rows(db)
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
    for answer in db.scalars(select(AiAnswer).where(AiAnswer.model != "offline-stub")).all():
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
            "markdown": draft.markdown,
            "title": draft.title,
            "sources": draft.sources or [],
        }
        for draft in drafts
    ]


@router.get("/api/india", tags=["dashboard"])
def india_search() -> dict:
    path = exports.OUTPUT_DIR / "india_search.csv"
    topics = {query: topic for topic, queries in TOPICS.items() for query in queries}
    rows = []
    if path.is_file():
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                rows.append({**row, "topic": topics.get(row["search"], "Other")})
    return {
        "rows": rows,
        "queries": len({r["search"] for r in rows}),
        "unique": len({r["suggestion"].casefold() for r in rows}),
        "questions": sum(r["type"] == "related_questions" for r in rows),
        "topics": dict(Counter(r["topic"] for r in rows).most_common()),
    }


@router.get("/api/answers", tags=["dashboard"])
def answer_explorer(db: Session = Depends(get_db)) -> list[dict]:
    """Keep original answers paired by measurement date and exact buyer question."""
    records = db.execute(
        select(AiAnswer, AiRun.run_date, PoolQuestion.intent)
        .join(AiRun, AiRun.id == AiAnswer.run_id)
        .outerjoin(PoolQuestion, PoolQuestion.question == AiAnswer.question)
        .where(AiRun.model != "offline-stub")
        .order_by(AiRun.run_date.desc(), PoolQuestion.id, AiAnswer.model)
    )
    return [
        {
            "date": day, "model": answer.model, "question": answer.question,
            "intent": intent or "other", "answer": answer.answer_text,
            "brands": answer.brands_mentioned or [], "citations": answer.citations or [],
        }
        for answer, day, intent in records
    ]


@router.get("/api/opportunities", tags=["dashboard"])
def opportunities(db: Session = Depends(get_db)) -> list[dict]:
    from app.pipeline.opportunities import rank

    return rank(db, exports.OUTPUT_DIR / "india_search.csv")


@router.get("/api/competitors", tags=["dashboard"])
def competitors() -> list[dict]:
    from app.collectors.competitors import read_pages

    return read_pages()


@router.get("/api/citations", tags=["dashboard"])
def citation_report():
    return {"rows": records(), "domains": DOMAINS}


@router.get("/api/monitor", tags=["dashboard"])
def monitoring(db: Session = Depends(get_db)) -> dict:
    return monitor.dashboard(answer_explorer(db), records())


@router.get("/api/advanced", tags=["dashboard"])
def advanced_report():
    from app.pipeline import advanced
    return dict(rows=advanced.read(), catalog=advanced.catalog(), models=advanced.models())


def snapshot(db: Session) -> dict:
    answers = answer_explorer(db)
    citations = citation_report()
    data = {
        "summary": _summary(db),
        "answers": answers,
        "advanced": advanced_report(),
        "monitor": monitor.dashboard(answers, citations["rows"]),
        "citations": citations,
        "opportunities": opportunities(db),
        "aliases": BRANDS,
        "studio": {"models": studio.models(), "formats": list(studio.FORMATS),
                   "tags": studio.TOPIC_TAGS, "disclaimer": studio.DISCLAIMER,
                   "protected": bool(studio.get_settings().service_api_key)},
        "websites": competitors(),
        "india": india_search(),
        "questions": _questions(db, limit=10000),
        "sov": _sov(db),
        "sources": _sources(db),
        "drafts": _drafts(db),
    }
    from app.evaluation import evaluate_snapshot
    data["evaluation"] = evaluate_snapshot(data)
    data["executive"] = assess(data)
    return data


@router.get("/api/assessment.pdf", tags=["dashboard"])
def assessment_pdf(db: Session = Depends(get_db)):
    from app.assessment_pdf import render
    return Response(render(snapshot(db)["executive"]), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="Pilgrim-GEO-Assessment.pdf"',
                             "Cache-Control": "no-store"})


def export_assessment(db):
    from app.assessment_pdf import render
    path = exports.OUTPUT_DIR / "Pilgrim-GEO-Assessment.pdf"
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(render(snapshot(db)["executive"]))
    return str(path)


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
