from app.pipeline import citations as c


def test_citation_attribution():
    assert c.owner(c.domain("https://shop.discoverpilgrim.com/item")) == "Pilgrim"
    assert not c.owner(c.domain("https://discoverpilgrim.com.example.org/pilgrim"))
    assert not c.domain("https://example.org@discoverpilgrim.com")
    assert not c.domain("javascript:alert(1)")


def test_references():
    pages = [{"url": "https://example.org", "id": 1, "title": "Test",
              "text": "First five words of this sample."}]
    ref = {"id": 1, "quote": "first FIVE words of  this"}
    row = c.validate({"answer": "Test", "citations": [ref, ref, {"id": 8}, None]}, pages)
    assert row["invalid"] == 2
    assert len(row["links"]) == 1 and row["links"][0]["matched"]
    ref["quote"] = "an invented quote with five words"
    link = c.validate({"answer": "Test", "citations": [ref]}, pages)["links"][0]
    assert not link["matched"] and not link["quote"]


def test_resume(monkeypatch, tmp_path):
    monkeypatch.setattr(c.exports, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(c, "default_models", lambda: ["groq:test", "stub"])
    monkeypatch.setattr(c, "get_settings", lambda: type("Settings", (), {"tavily_api_key": "test"}))
    monkeypatch.setattr(c, "retrieve", lambda q: [{"url": "https://example.org"}])
    monkeypatch.setattr(c, "ask", lambda *args: dict(answer="Test", links=[], invalid=0))
    assert c.measure(1)["status"] == "success"
    assert c.measure(1)["status"] == "success"
    assert len(c.records()) == 1
