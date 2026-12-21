from fastapi.testclient import TestClient

from app import studio
from app.main import app

client = TestClient(app)


def test_studio_versions(monkeypatch):
    monkeypatch.setattr(studio, "models", lambda: ["gemini:test"])
    row = dict(topic="Hard water", questions=["What about hard water?"], terms=["hard water"],
               urls=["https://example.org/question"], score=50, run_date="2026-12-01")
    monkeypatch.setattr(studio, "rank", lambda *args: [row])
    monkeypatch.setattr(studio, "read_pages", lambda: [])
    monkeypatch.setattr(studio, "generate", lambda *args: "# FAQ")
    brief = dict(topic=row["topic"], model="gemini:test", format="FAQ")
    assert client.post("/api/studio/generate", json={**brief, "format":"Product copy"}).status_code == 422
    assert client.post("/api/studio/generate", json={**brief, "product":"https://example.com"}).status_code == 422
    first = client.post("/api/studio/generate", json=brief).json()
    assert first["evidence"]["threads"] == row["urls"]
    url = f"/api/studio/{first['id']}/versions"
    assert client.post(url, json={"markdown":" "}).status_code == 422
    second = client.post(url, json={"markdown":"Guaranteed results"}).json()
    assert second["parent_id"] == first["id"]
    assert second["warnings"] == ["guaranteed"]
    assert client.get("/api/studio").json() == [second, first]
    assert "Guaranteed results" not in client.get("/").text


def test_studio_auth(monkeypatch):
    monkeypatch.setattr(studio.get_settings(), "service_api_key", "test-only")
    assert client.get("/api/studio").status_code == 401
    assert client.get("/api/studio", headers={"X-API-Key":"test-only"}).json() == []


def test_provider_error(monkeypatch):
    monkeypatch.setattr(studio, "models", lambda: ["groq:test"])
    monkeypatch.setattr(studio, "evidence", lambda *args: {})
    def fail(*args):
        raise ValueError("private details")
    monkeypatch.setattr(studio, "generate", fail)
    response = client.post("/api/studio/generate", json=dict(topic="Test", format="Blog", model="groq:test"))
    assert response.status_code == 502 and "private details" not in response.text
    assert client.get("/api/studio").json() == []
