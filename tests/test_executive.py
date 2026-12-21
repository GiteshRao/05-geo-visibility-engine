from fastapi.testclient import TestClient

from app.executive import first_pass
from app.main import app


def test_empty_report():
    with TestClient(app) as client:
        r = client.get("/api/assessment.pdf")
        assert r.status_code == 200 and r.content.startswith(b"%PDF")
        assert r.headers["content-type"] == "application/pdf"
        report = client.get("/api/snapshot").json()["executive"]
        assert report["own"] is None
        assert report["pilot"]["groups"][0]["rate"] == "N/A"


def test_first_pass():
    q = dict(question="Which shampoo?", category="Haircare", segment="Unbranded")
    row = dict(**q, model="gemini:a", mode="Unaided", date="2026-12-01",
               picks=[dict(brand="Pilgrim"),dict(brand="Pilgrim")])
    result = first_pass(dict(catalog=[q],rows=[dict(row,date="2026-12-02",picks=[]),row,
        dict(row,model="groq:b",picks=[dict(brand="Plum")])]))
    assert result["complete"] == 0
    assert result["groups"][0]["rate"] == "50.0%"
    assert result["categories"][0]["leader"] == "2 brands tied"
