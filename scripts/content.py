"""Manual trigger: build the best content drafts.

Usage: uv run python -m scripts.content
"""

from __future__ import annotations

import json

from app.db import SessionLocal, init_db
from app.pipeline.content import build_content_drafts


def main() -> None:
    init_db()
    with SessionLocal() as db:
        result = build_content_drafts(db)
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
