"""Share-of-voice runner.

For each model in the fixed pool of buyer questions: ask the question, detect
which brands the answer mentions (and which sources it cites), then aggregate to
one ShareOfVoice row per run_date / model / brand.

Idempotent per (run_date, model): re-running the same day replaces that model's
answers instead of duplicating them.
"""

from __future__ import annotations

import logging
import time
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.constants import BRANDS, POOL_QUESTIONS
from app.llm.registry import AnswerResult, default_models, get_adapter
from app.models import (
    AiAnswer,
    AiRun,
    PipelineRun,
    PoolQuestion,
    ShareOfVoice,
    utcnow,
)
from app.pipeline.brands import brand_citations, detect_brands

logger = logging.getLogger(__name__)


def seed_pool_questions(db: Session) -> int:
    """Ensure the fixed question pool exists. Safe to call every run."""
    existing = set(db.scalars(select(PoolQuestion.question)).all())
    added = 0
    for item in POOL_QUESTIONS:
        if item["question"] in existing:
            continue
        db.add(
            PoolQuestion(
                question=item["question"],
                category=item.get("category"),
                intent=item.get("intent"),
                active=True,
            )
        )
        added += 1
    db.commit()
    return added


def run_sov(db: Session, run_date: str | None = None, models: list[str] | None = None, *, resume_since=None) -> dict:
    run_date = run_date or date.today().isoformat()
    seed_pool_questions(db)
    questions = list(
        db.scalars(select(PoolQuestion.question).where(PoolQuestion.active.is_(True))).all()
    )
    models = models or default_models()

    pipeline = PipelineRun(kind="sov", run_date=run_date)
    if resume_since is not None:
        pipeline.started_at = resume_since
    db.add(pipeline)
    db.commit()

    results: dict[str, dict] = {}

    for model in models:
        adapter = get_adapter(model)
        ai_run = db.scalar(
            select(AiRun).where(AiRun.run_date == run_date, AiRun.model == model)
        )
        if ai_run is None:
            ai_run = AiRun(run_date=run_date, model=model, status="running")
            db.add(ai_run)
            db.commit()
        previous = {row.question: row for row in db.scalars(
            select(AiAnswer).where(AiAnswer.run_id == ai_run.id)
        )}
        # Keep the published rows intact while waiting for remote providers.
        fresh = {}
        if resume_since is not None:
            fresh = {q: AnswerResult(text=r.answer_text, citations=r.citations or [])
                     for q, r in previous.items() if q in questions and r.answer_text.strip()
                     and r.created_at.replace(tzinfo=None) >= resume_since.replace(tzinfo=None)}
        reused = set(fresh)
        for attempt in range(2):
            missing = [q for q in questions if q not in fresh]
            if not missing:
                break
            if attempt:
                time.sleep(6)
            for question in missing:
                try:
                    reply = adapter.answer(question)
                    if reply.text and reply.text.strip():
                        fresh[question] = reply
                except Exception as exc:
                    logger.warning("answer failed (%s, attempt %s): %s",
                                   model, attempt + 1, type(exc).__name__)

        retained = 0
        mention_counts = dict.fromkeys(BRANDS, 0)
        citation_totals = dict.fromkeys(BRANDS, 0)
        answered = 0
        # Replace the answers and their aggregates in one transaction.
        db.execute(delete(ShareOfVoice).where(
            ShareOfVoice.run_date == run_date, ShareOfVoice.model == model))
        for question, row in previous.items():
            if question not in questions:
                db.delete(row)
        for question in questions:
            row = previous.get(question)
            result = fresh.get(question)
            if result is None:
                if not row or not row.answer_text.strip():
                    continue
                retained += 1
                result = AnswerResult(text=row.answer_text, citations=row.citations or [])
            else:
                if row is None:
                    row = AiAnswer(run_id=ai_run.id, model=model, question=question)
                    db.add(row)
                row.answer_text = result.text
                row.citations = result.citations
                if question not in reused:
                    row.created_at = utcnow()
            answered += 1
            haystack = result.text + " " + " ".join(result.citations)
            brands = detect_brands(haystack)
            for brand in brands:
                mention_counts[brand] += 1
            for brand, count in brand_citations(result.citations).items():
                citation_totals[brand] += count
            row.brands_mentioned = brands
        ai_run.total_questions = answered
        ai_run.error = None
        if len(fresh) != len(questions):
            ai_run.error = f"Received {len(fresh)} of {len(questions)} fresh answers, retained {retained}"

        for brand in (BRANDS if answered else []):
            db.add(
                ShareOfVoice(
                    run_date=run_date,
                    model=model,
                    brand=brand,
                    answers_mentioning=mention_counts[brand],
                    total_questions=answered,
                    citation_count=citation_totals[brand],
                )
            )
        ai_run.status = "failed" if not answered else ("partial" if ai_run.error else "success")
        ai_run.finished_at = utcnow()
        db.commit()

        results[model] = {
            "total_questions": answered,
            "fresh": len(fresh), "retained": retained,
            "mentions": {b: c for b, c in mention_counts.items() if c},
        }

    pipeline.status = "success" if all(r["fresh"] == len(questions) for r in results.values()) else "partial"
    pipeline.finished_at = utcnow()
    pipeline.notes = f"models={models}"
    db.commit()

    return {"run_date": run_date, "models": models, "questions": len(questions), "results": results}
