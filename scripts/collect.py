"""Manual trigger: run the signal collector and print a summary.

Usage: uv run python scripts/collect.py
"""

from __future__ import annotations

import json

from app.collectors.runner import collect_all
from app.db import SessionLocal, init_db


def main() -> None:
    init_db()
    with SessionLocal() as db:
        result = collect_all(db)
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
