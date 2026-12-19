"""Dedup guarantee: a second collection run adds new data, never duplicates.

Uses a throwaway SQLite file, pointed at via DATABASE_URL before app imports.
"""

from __future__ import annotations

import os
import tempfile

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["ENABLE_LIVE_SOURCES"] = "false"  # seed collector only -> deterministic

from sqlalchemy import func, select  # noqa: E402

from app.collectors.runner import collect_all  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402
from app.models import Signal  # noqa: E402


def _count(db) -> int:
    return db.scalar(select(func.count()).select_from(Signal)) or 0


def test_collection_is_idempotent() -> None:
    init_db()
    with SessionLocal() as db:
        first = collect_all(db)
        after_first = _count(db)
        second = collect_all(db)
        after_second = _count(db)

    assert after_first > 0, "seed data should be collected"
    assert first["new"] == after_first, "first run should insert every seed row"
    assert second["new"] == 0, "second run must add no duplicates"
    assert after_second == after_first, "row count must be stable across runs"


def test_content_hash_is_stable() -> None:
    from app.collectors.base import RawSignal

    a = RawSignal(source="seed", external_id="x1", title="Hello", body="World")
    b = RawSignal(source="pullpush", external_id="x1", title="Hello", body="World")
    # Same Reddit id from two different mirrors -> same hash -> collapsed.
    assert a.content_hash == b.content_hash
