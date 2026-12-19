"""PullPush.io collector (Pushshift successor) — free, no API key.

Public read-only Reddit archive. Chosen as the primary signal source while the
official Reddit OAuth request is pending. See BUILD_LOG for the rationale and
the ToS note (mirrors are public read APIs, not authenticated scraping).
"""

from __future__ import annotations

import logging

import httpx

from app.collectors.base import RawSignal, to_utc
from app.config import get_settings
from app.constants import QUERIES, SUBREDDITS

logger = logging.getLogger(__name__)


def _row_to_signal(row: dict, query: str) -> RawSignal:
    permalink = row.get("permalink") or row.get("full_link")
    if permalink and permalink.startswith("http"):
        url = permalink
    elif permalink:
        url = f"https://www.reddit.com{permalink}"
    else:
        url = None

    return RawSignal(
        source="pullpush",
        external_id=row.get("id"),
        subreddit=row.get("subreddit"),
        title=row.get("title", "") or "",
        body=row.get("selftext", "") or "",
        url=url,
        author=row.get("author"),
        created_utc=to_utc(row.get("created_utc")),
        score=row.get("score"),
        num_comments=row.get("num_comments"),
        query=query,
    )


def fetch(
    queries: list[str] | None = None,
    subreddits: list[str] | None = None,
    size: int = 100,
    timeout: float = 30.0,
) -> list[RawSignal]:
    settings = get_settings()
    queries = queries or QUERIES
    subreddits = subreddits or SUBREDDITS

    signals: list[RawSignal] = []
    headers = {"User-Agent": settings.reddit_user_agent}
    with httpx.Client(
        base_url=settings.pullpush_base_url, timeout=timeout, headers=headers
    ) as client:
        for subreddit in subreddits:
            for query in queries:
                try:
                    response = client.get(
                        "/reddit/search/submission/",
                        params={"q": query, "subreddit": subreddit, "size": size, "sort": "desc"},
                    )
                    response.raise_for_status()
                    payload = response.json()
                except Exception as exc:  # noqa: BLE001 - never let one query kill the run
                    logger.warning("pullpush query failed (%s / %s): %s", subreddit, query, exc)
                    continue
                for row in payload.get("data", []):
                    signals.append(_row_to_signal(row, query))
    return signals
