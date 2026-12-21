from fastapi.testclient import TestClient

from app.main import app
from app.collectors import competitors as sites


def test_domain_and_page_filters():
    def parse(url):
        return sites.classify("Pilgrim", {"title": "Hair growth serum", "url": url})

    assert not parse("https://discoverpilgrim.com.fake.org/products/hair")
    assert not parse("https://discoverpilgrim.com/products/hair.json")
    assert not parse("https://discoverpilgrim.com/products/hair/reviews")
    row = parse("https://discoverpilgrim.com/products/hair?utm_source=test")
    assert row["url"].endswith("/hair")
    assert row["topics"] == ["Hair growth", "Hair serum"]


def test_translation_and_schema():
    rows = [{"brand": "WOW Skin Science", "kind": "Article", "url": "https://www.buywow.com/blog/onion-oil"+suffix}
            for suffix in ("-hi", "", "-pa")]
    assert sites.clean(rows) == [rows[1]]
    assert sites.schema_types('<script type="application/ld+json">{"@graph":[{"@type":"Product"},{"@type":"FAQPage"}]}</script>') == ["FAQPage", "Product"]
    assert sites.schema_types("<p>Product</p>") == []


def test_preserve_sources_after_failure(monkeypatch):
    row = sites.classify("Pilgrim", {"title": "Hair mask", "url": "https://discoverpilgrim.com/products/hair-mask"})
    sites.save([row])
    monkeypatch.setattr(sites.get_settings(), "tavily_api_key", "test")
    monkeypatch.setattr(sites, "sample", lambda brand: [])
    assert "Pilgrim" in sites.collect()["not_refreshed"]
    assert TestClient(app).get("/api/competitors").json() == [row]
