"""Offline seed collector: deterministic, synthetic Reddit-shaped threads.

Used so the pipeline always has data to group/demo even when live mirrors are
rate-limited or unreachable. Clearly labelled via source="seed".
"""

from __future__ import annotations

import json
from pathlib import Path

from app.collectors.base import RawSignal, to_utc

SEED_PATH = Path(__file__).resolve().parent.parent / "seed" / "reddit_seed.jsonl"


def fetch() -> list[RawSignal]:
    signals: list[RawSignal] = []
    if not SEED_PATH.exists():
        return signals

    with SEED_PATH.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            permalink = row.get("permalink")
            signals.append(
                RawSignal(
                    source="seed",
                    external_id=row.get("id"),
                    subreddit=row.get("subreddit"),
                    title=row.get("title", ""),
                    body=row.get("selftext", ""),
                    url=f"https://www.reddit.com{permalink}" if permalink else None,
                    author=row.get("author"),
                    created_utc=to_utc(row.get("created_utc")),
                    score=row.get("score"),
                    num_comments=row.get("num_comments"),
                    query=row.get("query"),
                )
            )
    return signals
