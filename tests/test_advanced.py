from collections import Counter
from types import SimpleNamespace

import pytest

from app.pipeline import advanced as a


def test_catalog():
    rows = a.catalog()
    assert len(set(r["question"] for r in rows)) == 240
    assert Counter(r["segment"] for r in rows) == {"Unbranded":200, "Branded":40}
    assert all(("Pilgrim" in r["question"]) == (r["segment"]=="Branded") for r in rows)
    assert len({r["category"] for r in rows[:4]}) == 4


def test_source_and_brand():
    pick = dict(brand="DiscoverPilgrim", product="Serum", reason="Sample", tone="Mixed", source=1)
    pages = [dict(id=1, url="https://discoverpilgrim.com")]
    result = a.parse(dict(picks=[pick]), pages)[0]
    assert result["tone"] == "mixed" and result["brand"] == "Pilgrim"
    assert result["url"] == pages[0]["url"]
    assert a.parse(dict(picks=[pick]), [])[0]["url"] == ""
    for invalid in [dict(source=2), dict(source=True), dict(tone="unknown")]:
        with pytest.raises(ValueError):
            a.parse(dict(picks=[pick | invalid]), pages)


def test_resume(monkeypatch):
    monkeypatch.setattr(a, "models", lambda: ["groq:test"])
    monkeypatch.setattr(a, "get_settings", lambda: SimpleNamespace(tavily_api_key="test"))
    monkeypatch.setattr(a, "retrieve", lambda q: [])
    monkeypatch.setattr(a, "ask", lambda *args: [])
    assert a.measure(1)["missing"] == 1
    assert a.read()[0]["mode"] == "Unaided"
    monkeypatch.setattr(a, "retrieve", lambda q: [dict(url="https://example.org")])
    assert a.measure(1)["added"] == 1
    assert a.measure(1)["added"] == 0
    assert len(a.read()) == 2
