"""Shared pytest setup.

Points the app at a throwaway SQLite DB before any app import, and gives every
test a clean schema so tests are order-independent.
"""

from __future__ import annotations

import os
import tempfile

import pytest

for key in ("SERPAPI_API_KEY", "FIRECRAWL_API_KEY", "TAVILY_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY"):
    os.environ[key] = ""

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["ENABLE_LIVE_SOURCES"] = "false"  # deterministic: seed collector only
os.environ["RESTORE_ASSESSMENT"] = "false"
os.environ["RUN_ON_STARTUP"] = "false"  # no background pipeline jobs during tests


@pytest.fixture(autouse=True)
def _fresh_db(tmp_path, monkeypatch):
    from app import exports

    monkeypatch.setattr(exports, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(exports, "CONTENT_DIR", tmp_path / "content")
    from app import models  # noqa: F401  (register mappers)
    from app.db import Base, engine

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
