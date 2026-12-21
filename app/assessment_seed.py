"""Portable assessment data for a fresh Render SQLite instance."""
import json
from datetime import datetime
from pathlib import Path

from sqlalchemy import DateTime, select

from app.models import (AiAnswer, AiRun, ContentDraft, PipelineRun, PoolQuestion,
                        QuestionGroup, ShareOfVoice, Signal, SignalGroupMap, StudioDraft)

SEED = Path(__file__).parent / "seed" / "assessment.json"
TABLES = (Signal, QuestionGroup, SignalGroupMap, PoolQuestion, AiRun, AiAnswer,
          ShareOfVoice, ContentDraft, PipelineRun)
EXCLUDED = {"body", "author", "external_id", "subreddit", "query", "notes", "error", "centroid"}


def export_public(db):
    grouped = select(SignalGroupMap.signal_id)
    real_runs = select(AiRun.id).where(AiRun.model != "offline-stub")
    filters = {Signal: Signal.id.in_(grouped), AiRun: AiRun.id.in_(real_runs),
               AiAnswer: AiAnswer.run_id.in_(real_runs),
               ShareOfVoice: ShareOfVoice.model != "offline-stub",
               PipelineRun: PipelineRun.id == select(PipelineRun.id).order_by(
                   PipelineRun.started_at.desc(), PipelineRun.id.desc()).limit(1).scalar_subquery()}
    data = {}
    for model in TABLES:
        cols = [c for c in model.__table__.columns if c.name not in EXCLUDED]
        query = select(*cols).where(filters.get(model, True)).order_by(model.id)
        data[model.__tablename__] = [dict(r) for r in db.execute(query).mappings()]
    if not data["ai_answers"] or not data["signals"]:
        raise ValueError("Refusing to export an empty benchmark")
    return json.dumps(data, default=datetime.isoformat, ensure_ascii=False, indent=1)


def restore_empty(db, data=None):
    if db.get_bind().dialect.name != "sqlite":
        raise ValueError("Assessment bootstrap requires SQLite")
    if any(db.scalar(select(model.id).limit(1)) is not None for model in (*TABLES, StudioDraft)):
        return False
    if data is None:
        data = json.loads(SEED.read_text(encoding="utf-8"))
    for model in TABLES:
        rows = data[model.__tablename__]
        for row in rows:
            for c in model.__table__.columns:
                if isinstance(c.type, DateTime) and row.get(c.name):
                    row[c.name] = datetime.fromisoformat(row[c.name])
        if rows:
            db.execute(model.__table__.insert(), rows)
    db.commit()
    return True
