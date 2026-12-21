"""Collection orchestrator: fetch from enabled sources, dedupe by hash, persist.

Dedup guarantee (the brief tests this): a row is inserted only when its
content_hash is new. A second run therefore adds new signals and never
duplicates existing ones.
"""

from __future__ import annotations

import logging
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collectors import arctic_shift, pullpush, reddit_oauth, seed, tavily
from app.collectors.base import RawSignal
from app.collectors.discovery import fill_dates, search_india
from app.config import get_settings
from app.models import PipelineRun, Signal, utcnow

logger = logging.getLogger(__name__)


def _sources():
    """Active (name, fetch_fn) pairs, in priority order.

    Tavily discovers forum threads (incl. Indian forums); PullPush + Arctic Shift
    add the Indian subreddits the brief names. They run together so the question
    groups reflect recent Indian consumer discussion, not only one source.
    """
    settings = get_settings()
    sources: list[tuple[str, object]] = []
    if settings.tavily_api_key:
        sources.append(("tavily", tavily.fetch))
    sources.append(("seed", seed.fetch))
    if settings.enable_live_sources:
        sources.append(("pullpush", pullpush.fetch))
        sources.append(("arctic_shift", arctic_shift.fetch))
        if settings.has_reddit_oauth:
            sources.append(("reddit_oauth", reddit_oauth.fetch))
    return sources


def _persist(db: Session, sig: RawSignal) -> bool:
    """Insert if content_hash is unseen. Returns True when a new row is added."""
    if db.scalar(select(Signal.id).where(Signal.content_hash == sig.content_hash)):
        return False
    db.add(
        Signal(
            source=sig.source,
            external_id=sig.external_id,
            subreddit=sig.subreddit,
            title=sig.title,
            body=sig.body,
            url=sig.url,
            author=sig.author,
            created_utc=sig.created_utc,
            score=sig.score,
            num_comments=sig.num_comments,
            is_question=sig.is_question,
            query=sig.query,
            content_hash=sig.content_hash,
        )
    )
    return True


def collect_all(db: Session, include_seed: bool = True) -> dict:
    run = PipelineRun(kind="collect", run_date=date.today().isoformat())
    db.add(run)
    db.commit()

    fetched = 0
    new = 0
    per_source: dict[str, int] = {}
    seen: set[str] = set()
    notes: list[str] = []

    for name, fetch in _sources():
        if name == "seed" and not include_seed:
            continue
        try:
            signals = fetch()
        except Exception as exc:  # noqa: BLE001 - one bad source must not abort collection
            notes.append(f"{name}: ERROR {exc}")
            logger.exception("collector %s failed", name)
            continue

        if name == "tavily":
            existing = set(db.scalars(select(Signal.content_hash).where(Signal.source == name)))
            try:
                tavily.enrich_dates([s for s in signals if s.content_hash not in existing])
            except Exception as exc:
                notes.append(f"Date lookup failed: {type(exc).__name__}")
        added = 0
        for sig in signals:
            fetched += 1
            digest = sig.content_hash
            if digest in seen:  # same item from two mirrors in this run
                continue
            seen.add(digest)
            if _persist(db, sig):
                added += 1
                new += 1
        per_source[name] = added
        db.commit()

    settings = get_settings()
    extra = {}
    for task, key, action in (
        ("firecrawl_dates", settings.firecrawl_api_key, lambda: fill_dates(db)),
        ("serpapi_suggestions", settings.serpapi_api_key, search_india),
    ):
        if key:
            try:
                extra[task] = action()
            except Exception as exc:
                db.rollback()
                notes.append(f"{task}: {type(exc).__name__}")
                logger.warning("%s failed (%s)", task, type(exc).__name__)
                extra[task] = None

    run.items_in = fetched
    run.items_new = new
    run.status = "partial" if notes else "success"
    run.finished_at = utcnow()
    run.notes = "; ".join(notes + [f"new={per_source}"])
    db.commit()

    return {
        "run_id": run.id,
        "run_date": run.run_date,
        "fetched": fetched,
        "new": new,
        "per_source": per_source,
        "enrichment": extra,
    }
