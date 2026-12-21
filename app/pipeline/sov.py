"""Share-of-voice runner.

For each model in the fixed pool of buyer questions: ask the question, detect
which brands the answer mentions (and which sources it cites), then aggregate to
one ShareOfVoice row per run_date / model / brand.

Idempotent per (run_date, model): re-running the same day replaces that model's
answers instead of duplicating them.
"""

from __future__ import annotations

import logging
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.constants import BRANDS, POOL_QUESTIONS
from app.llm.registry import default_models, get_adapter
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


def run_sov(db: Session, run_date: str | None = None, models: list[str] | None = None) -> dict:
    run_date = run_date or date.today().isoformat()
    seed_pool_questions(db)
    questions = list(
        db.scalars(select(PoolQuestion.question).where(PoolQuestion.active.is_(True))).all()
    )
    models = models or default_models()

    pipeline = PipelineRun(kind="sov", run_date=run_date)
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
        else:  # same-day re-run: replace rather than duplicate
            db.execute(delete(AiAnswer).where(AiAnswer.run_id == ai_run.id))
            db.execute(
                delete(ShareOfVoice).where(
                    ShareOfVoice.run_date == run_date, ShareOfVoice.model == model
                )
            )
            ai_run.status = "running"
            ai_run.error = None
            db.commit()

        ai_run.total_questions = len(questions)
        mention_counts = {brand: 0 for brand in BRANDS}
        citation_totals = {brand: 0 for brand in BRANDS}

        answered = 0
        for question in questions:
            try:
                result = adapter.answer(question)
            except Exception as exc:  # noqa: BLE001 - skip one question, keep the run
                logger.warning("answer failed (%s / %s): %s", model, question, exc)
                continue
            answered += 1
            haystack = result.text + " " + " ".join(result.citations)
            brands = detect_brands(haystack)
            for brand in brands:
                mention_counts[brand] += 1
            for brand, count in brand_citations(result.citations).items():
                citation_totals[brand] += count
            db.add(
                AiAnswer(
                    run_id=ai_run.id,
                    model=model,
                    question=question,
                    answer_text=result.text,
                    brands_mentioned=brands,
                    citations=result.citations,
                )
            )
        ai_run.total_questions = answered
        if answered != len(questions):
            ai_run.error = f"Received {answered} of {len(questions)} answers"
        if not answered:
            ai_run.status = "failed"
            ai_run.finished_at = utcnow()
            db.commit()
            results[model] = {"total_questions": 0, "mentions": {}}
            continue
        db.commit()

        for brand in BRANDS:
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
        ai_run.status = "partial" if ai_run.error else "success"
        ai_run.finished_at = utcnow()
        db.commit()

        results[model] = {
            "total_questions": answered,
            "mentions": {b: c for b, c in mention_counts.items() if c},
        }

    pipeline.status = "success" if all(r["total_questions"] == len(questions) for r in results.values()) else "partial"
    pipeline.finished_at = utcnow()
    pipeline.notes = f"models={models}"
    db.commit()

    return {"run_date": run_date, "models": models, "questions": len(questions), "results": results}
