"""Manual trigger: run the share-of-voice measurement.

Usage: uv run python -m scripts.sov
"""

from __future__ import annotations

import json

from app.db import SessionLocal, init_db
from app.pipeline.sov import run_sov


def main() -> None:
    init_db()
    with SessionLocal() as db:
        result = run_sov(db)
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
