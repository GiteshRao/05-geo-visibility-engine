from datetime import date

import httpx
import pytest

from app.collectors import discovery


def test_start_date():
    parse = discovery.start_date
    assert parse("Start date [Jul 15, 2016](url) [Aug 3, 2023]").date() == date(2016, 7, 15)
    assert parse("Reply [Jul 15, 2016]") is None
    assert parse("Start date [Feb 30, 2020]") is None
    assert not discovery.eligible("https://fakehairlosstalk.com/interact/threads/a")


def test_suggestions(monkeypatch, tmp_path):
    monkeypatch.setattr(discovery, "SEARCHES", ("sample",))
    def get(self, url, params):
        assert params["gl"] == "in"
        return httpx.Response(200, json={
            "related_questions": [{"question": "Which shampoo?"}] * 2,
            "related_searches": [{"query": "hair care"}],
        })
    monkeypatch.setattr(httpx.Client, "get", get)
    path = tmp_path / "search.csv"
    assert discovery.search_india(path) == 2
    assert len(path.read_text().splitlines()) == 3
    monkeypatch.setattr(httpx.Client, "get", lambda *a, **kw: httpx.Response(401))
    with pytest.raises(RuntimeError, match="401"):
        discovery.search_india(path)
    assert len(path.read_text().splitlines()) == 3
