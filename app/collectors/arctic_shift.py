"""Arctic Shift collector — free public Reddit archive (no key).

Secondary source: used to backfill anything PullPush missed. Endpoint shapes are
parsed defensively so an API change degrades gracefully instead of crashing a run.
"""

from __future__ import annotations

import logging

import httpx

from app.collectors.base import RawSignal, to_utc
from app.config import get_settings
from app.constants import QUERIES, SUBREDDITS

logger = logging.getLogger(__name__)


def _row_to_signal(row: dict, query: str) -> RawSignal:
    reddit_id = row.get("id") or row.get("name")
    permalink = row.get("permalink")
    if permalink and permalink.startswith("http"):
        url = permalink
    elif permalink:
        url = f"https://www.reddit.com{permalink}"
    elif reddit_id:
        url = f"https://www.reddit.com/comments/{reddit_id}"
    else:
        url = None

    return RawSignal(
        source="arctic_shift",
        external_id=reddit_id,
        subreddit=row.get("subreddit"),
        title=row.get("title", "") or "",
        body=row.get("selftext", "") or row.get("body", "") or "",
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
    limit: int = 100,
    timeout: float = 30.0,
) -> list[RawSignal]:
    settings = get_settings()
    queries = queries or QUERIES
    subreddits = subreddits or SUBREDDITS

    signals: list[RawSignal] = []
    headers = {"User-Agent": settings.reddit_user_agent}
    with httpx.Client(
        base_url=settings.arctic_shift_base_url, timeout=timeout, headers=headers
    ) as client:
        for subreddit in subreddits:
            for query in queries:
                try:
                    response = client.get(
                        "/api/posts/search",
                        params={"subreddit": subreddit, "query": query, "limit": limit},
                    )
                    response.raise_for_status()
                    payload = response.json()
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "arctic shift query failed (%s / %s): %s", subreddit, query, exc
                    )
                    continue
                rows = payload.get("data") if isinstance(payload, dict) else payload
                for row in rows or []:
                    signals.append(_row_to_signal(row, query))
    return signals
