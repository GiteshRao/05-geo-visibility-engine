"""Official Reddit OAuth collector — BUILT BUT DISABLED.

The access request is pending. Once REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET are
set, this adapter activates automatically and can be added to the source list in
runner.collect_all() with no other refactor.

Uses the app-only (client_credentials) flow: no user login, no scraping.
"""

from __future__ import annotations

import logging

import httpx

from app.collectors.base import RawSignal, to_utc
from app.config import get_settings
from app.constants import QUERIES, SUBREDDITS

logger = logging.getLogger(__name__)

TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
API_BASE = "https://oauth.reddit.com"


def _get_token(client: httpx.Client, client_id: str, client_secret: str, ua: str) -> str:
    response = client.post(
        TOKEN_URL,
        data={"grant_type": "client_credentials"},
        auth=(client_id, client_secret),
        headers={"User-Agent": ua},
    )
    response.raise_for_status()
    return response.json()["access_token"]


def _row_to_signal(row: dict, query: str) -> RawSignal:
    data = row.get("data", row)
    reddit_id = data.get("id")
    permalink = data.get("permalink")
    url = (
        f"https://www.reddit.com{permalink}"
        if permalink
        else (f"https://www.reddit.com/comments/{reddit_id}" if reddit_id else None)
    )
    return RawSignal(
        source="reddit_oauth",
        external_id=reddit_id,
        subreddit=data.get("subreddit"),
        title=data.get("title", "") or "",
        body=data.get("selftext", "") or "",
        url=url,
        author=data.get("author"),
        created_utc=to_utc(data.get("created_utc")),
        score=data.get("score"),
        num_comments=data.get("num_comments"),
        query=query,
    )


def fetch(
    queries: list[str] | None = None,
    subreddits: list[str] | None = None,
    limit: int = 100,
    timeout: float = 30.0,
) -> list[RawSignal]:
    settings = get_settings()
    if not settings.has_reddit_oauth:
        logger.info("reddit_oauth adapter disabled (credentials not configured)")
        return []

    queries = queries or QUERIES
    subreddits = subreddits or SUBREDDITS
    signals: list[RawSignal] = []
    headers = {"User-Agent": settings.reddit_user_agent}

    with httpx.Client(timeout=timeout, headers=headers) as client:
        try:
            token = _get_token(
                client,
                settings.reddit_client_id,
                settings.reddit_client_secret,
                settings.reddit_user_agent,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("reddit oauth token failed: %s", exc)
            return []

        auth_headers = {**headers, "Authorization": f"Bearer {token}"}
        for subreddit in subreddits:
            for query in queries:
                try:
                    response = client.get(
                        f"{API_BASE}/r/{subreddit}/search",
                        params={
                            "q": query,
                            "restrict_sr": 1,
                            "sort": "new",
                            "limit": limit,
                            "type": "link",
                        },
                        headers=auth_headers,
                    )
                    response.raise_for_status()
                    payload = response.json()
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "reddit oauth query failed (%s / %s): %s", subreddit, query, exc
                    )
                    continue
                for row in payload.get("data", {}).get("children", []):
                    signals.append(_row_to_signal(row, query))
    return signals
