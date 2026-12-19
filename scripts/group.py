"""Manual trigger: rebuild question groups from collected signals.

Usage: uv run python -m scripts.group
"""

from __future__ import annotations

import json

from app.db import SessionLocal, init_db
from app.pipeline.grouping import build_groups


def main() -> None:
    init_db()
    with SessionLocal() as db:
        result = build_groups(db)
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
