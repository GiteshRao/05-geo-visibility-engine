"""SQLAlchemy models: signals, question groups, SoV runs, content drafts."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Signal(Base):
    """A raw public post/comment/question. Deduped by content_hash."""

    __tablename__ = "signals"

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(40), index=True)
    external_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    subreddit: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    author: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_utc: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    num_comments: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_question: Mapped[bool] = mapped_column(default=False)
    query: Mapped[str | None] = mapped_column(String(160), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    group_links: Mapped[list[SignalGroupMap]] = relationship(
        back_populates="signal", cascade="all, delete-orphan"
    )


class QuestionGroup(Base):
    """A cluster of similar questions with a canonical label."""

    __tablename__ = "question_groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    canonical_question: Mapped[str] = mapped_column(Text)
    keywords: Mapped[list | None] = mapped_column(JSON, nullable=True)
    mentions: Mapped[int] = mapped_column(Integer, default=0)
    first_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    latest_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recency_score: Mapped[float] = mapped_column(Float, default=0.0)
    opportunity_score: Mapped[float] = mapped_column(Float, default=0.0)
    centroid: Mapped[list | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    links: Mapped[list[SignalGroupMap]] = relationship(
        back_populates="group", cascade="all, delete-orphan"
    )


class SignalGroupMap(Base):
    """Many-to-many link between a signal and the group it belongs to."""

    __tablename__ = "signal_group_map"
    __table_args__ = (UniqueConstraint("signal_id", "group_id", name="uq_signal_group"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    signal_id: Mapped[int] = mapped_column(
        ForeignKey("signals.id", ondelete="CASCADE"), index=True
    )
    group_id: Mapped[str] = mapped_column(
        ForeignKey("question_groups.group_id", ondelete="CASCADE"), index=True
    )
    similarity: Mapped[float | None] = mapped_column(Float, nullable=True)

    signal: Mapped[Signal] = relationship(back_populates="group_links")
    group: Mapped[QuestionGroup] = relationship(back_populates="links")


class PoolQuestion(Base):
    """The fixed set of buyer questions measured every SoV run."""

    __tablename__ = "pool_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    question: Mapped[str] = mapped_column(Text, unique=True)
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    intent: Mapped[str | None] = mapped_column(String(80), nullable=True)
    active: Mapped[bool] = mapped_column(default=True)


class AiRun(Base):
    """One share-of-voice measurement for one model on one date."""

    __tablename__ = "ai_runs"
    __table_args__ = (UniqueConstraint("run_date", "model", name="uq_run_model"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    run_date: Mapped[str] = mapped_column(String(10), index=True)  # YYYY-MM-DD
    model: Mapped[str] = mapped_column(String(80), index=True)
    status: Mapped[str] = mapped_column(String(20), default="running")
    total_questions: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    answers: Mapped[list[AiAnswer]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class AiAnswer(Base):
    """A single model answer to a pool question, with detected brands/citations."""

    __tablename__ = "ai_answers"
    __table_args__ = (UniqueConstraint("run_id", "question", name="uq_run_question"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("ai_runs.id", ondelete="CASCADE"), index=True)
    model: Mapped[str] = mapped_column(String(80), index=True)
    question: Mapped[str] = mapped_column(Text)
    answer_text: Mapped[str] = mapped_column(Text)
    brands_mentioned: Mapped[list | None] = mapped_column(JSON, nullable=True)
    citations: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    run: Mapped[AiRun] = relationship(back_populates="answers")


class ShareOfVoice(Base):
    """Aggregated share of voice: one row per run_date / model / brand."""

    __tablename__ = "share_of_voice"
    __table_args__ = (UniqueConstraint("run_date", "model", "brand", name="uq_sov"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    run_date: Mapped[str] = mapped_column(String(10), index=True)
    model: Mapped[str] = mapped_column(String(80), index=True)
    brand: Mapped[str] = mapped_column(String(80), index=True)
    answers_mentioning: Mapped[int] = mapped_column(Integer, default=0)
    total_questions: Mapped[int] = mapped_column(Integer, default=0)
    citation_count: Mapped[int] = mapped_column(Integer, default=0)


class ContentDraft(Base):
    """A generated content draft grounded in real source threads."""

    __tablename__ = "content_drafts"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    format: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(Text)
    markdown: Mapped[str] = mapped_column(Text)
    sources: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PipelineRun(Base):
    """Audit log for each pipeline execution (collection, grouping, SoV, content)."""

    __tablename__ = "pipeline_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)
    run_date: Mapped[str] = mapped_column(String(10), index=True)
    status: Mapped[str] = mapped_column(String(20), default="running")
    items_in: Mapped[int] = mapped_column(Integer, default=0)
    items_new: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class StudioDraft(Base):
    """Append-only editorial versions, independent of weekly generated drafts."""
    __tablename__ = "studio_drafts"

    id: Mapped[int] = mapped_column(primary_key=True)
    topic: Mapped[str] = mapped_column(String(120))
    format: Mapped[str] = mapped_column(String(30))
    model: Mapped[str] = mapped_column(String(100))
    markdown: Mapped[str] = mapped_column(Text)
    evidence: Mapped[dict] = mapped_column(JSON)
    parent_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
