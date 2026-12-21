"""Shared signal contract + normalisation/hashing helpers used by all collectors."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

_WS = re.compile(r"\s+")
_QUESTION_WORDS = (
    "how",
    "why",
    "what",
    "when",
    "which",
    "should",
    "is",
    "are",
    "does",
    "do",
    "can",
    "any",
    "best",
    "need",
    "help",
    "recommend",
)


@dataclass
class RawSignal:
    """A normalised signal emitted by every collector, before persistence."""

    source: str
    title: str = ""
    body: str = ""
    external_id: str | None = None
    subreddit: str | None = None
    url: str | None = None
    author: str | None = None
    created_utc: datetime | None = None
    score: int | None = None
    num_comments: int | None = None
    query: str | None = None

    @property
    def text(self) -> str:
        return f"{self.title}\n{self.body}".strip()

    @property
    def content_hash(self) -> str:
        """Stable dedup key.

        Prefers the Reddit id (shared by every mirror, so PullPush and Arctic
        Shift collapse to one row); falls back to the normalised text when no id.
        """
        if self.external_id:
            return hashlib.sha256(f"reddit:{self.external_id}".encode()).hexdigest()
        return hashlib.sha256(normalize_text(self.text).encode()).hexdigest()

    @property
    def is_question(self) -> bool:
        return looks_like_question(self.text)


def normalize_text(text: str) -> str:
    return _WS.sub(" ", (text or "").strip().lower())


def looks_like_question(text: str) -> bool:
    """Heuristic: does this read like a question or a request for advice?"""
    cleaned = normalize_text(text)
    if not cleaned:
        return False
    if cleaned.startswith(("home remedies for ", "remedies for ")) or "please suggest" in cleaned:
        return True
    if cleaned.startswith(("recommendations for hair products", "fine hair / help", "hair regrowth serums","hair thickening product recommendations","products that actually work","very fine hair and breakage","rapid hair shedding","please help")):
        return True
    if "?" in cleaned:
        return True
    first = cleaned.split(" ", 1)[0]
    return first in _QUESTION_WORDS


def to_utc(epoch: float | int | None) -> datetime | None:
    if not epoch:
        return None
    try:
        return datetime.fromtimestamp(float(epoch), tz=timezone.utc)
    except (ValueError, OSError, OverflowError):
        return None
