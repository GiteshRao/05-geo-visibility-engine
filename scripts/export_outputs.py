"""Write the required output/ artefacts (questions.csv, share_of_voice.csv, content/).

Usage: uv run python -m scripts.export_outputs
"""

from __future__ import annotations

import json

from app.db import SessionLocal, init_db
from app.exports import export_all


def main() -> None:
    init_db()
    with SessionLocal() as db:
        result = export_all(db)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
