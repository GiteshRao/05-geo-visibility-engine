"""Sample public, indexed hair-care pages on official brand domains."""
import csv
import json
import time
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from urllib.parse import urlsplit

import httpx

from app import exports
from app.config import get_settings

DOMAINS = {
    "Pilgrim": "discoverpilgrim.com", "Minimalist": "beminimalist.co",
    "Mamaearth": "mamaearth.in", "The Derma Co": "thedermaco.com",
    "Plum": "plumgoodness.com", "WOW Skin Science": "buywow.com",
}
QUERIES = (
    "hair fall hair growth serum rosemary onion hair oil products",
    "anti dandruff shampoo hair fall thinning hair conditioner products",
    "blog hair loss causes hard water postpartum hair fall hair growth tips",
    "hair masks mask damaged hair conditioner",
    "postpartum hair loss after pregnancy hair fall onion hair oil",
)
WOW_QUERY = "site:buywow.com/brands/wow-skin-science/products/ hair growth shampoo hair serum"
TOPICS = {
    "Dandruff": r"dandruff|flaky scalp",
    "Hair fall": r"hair (?:fall|loss|shedding)|anti hairfall|hairfall",
    "Hair growth": r"hair (?:re)?growth|grow hair|hair thinning",
    "Hard water": r"hard water",
    "Postpartum": r"post ?partum|after pregnancy",
    "Rosemary": r"rosemary",
    "Onion": r"onion",
    "Biotin": r"biotin",
    "Hair serum": r"serum",
    "Shampoo": r"shampoo",
    "Hair oil": r"\boils?\b",
    "Conditioner": r"conditioner",
    "Hair mask": r"mask",
}


def classify(brand, item):
    url = urlsplit(item.get("url") or "")
    host = DOMAINS[brand]
    if url.scheme != "https" or url.netloc not in (host, "www." + host):
        return None
    title = " ".join((item.get("title") or "").split())
    if not title or title[0] in "=+-@":
        return None
    path = url.path.rstrip("/")
    if brand == "WOW Skin Science" and "/brands/" in path and "/brands/wow-skin-science/" not in path:
        return None
    if re.match(r"^/en-(?!in/)[a-z]{2}/", path):
        return None
    if title.startswith(("http://", "https://")):
        title = path.split("/")[-1].replace("-", " ").title()
    if path.endswith((".oembed", ".json", ".js", "/reviews", ".xml")):
        return None
    if "/products/" in path or "/product/" in path:
        kind = "Product"
    elif re.search(r"/(blogs?|articles?)/", path):
        kind = "Article"
    elif "/collections/" in path:
        kind = "Collection"
    else:
        return None
    slug = path.rsplit("/", 1)[-1]
    text = re.sub(r"[-_+]+", " ", (title + " " + slug).lower())
    if not re.search(r"hair|scalp|dandruff|shampoo|conditioner", text):
        return None
    topics = [name for name, pattern in TOPICS.items() if re.search(pattern, text)]
    if not topics:
        return None
    return dict(brand=brand, kind=kind, title=title, url=f"https://{url.netloc}{path}",
                topics=topics, checked=date.today().isoformat(), faq="Unchecked", schema="Unchecked")


def sample(brand, queries=QUERIES):
    rows = {}
    try:
        with httpx.Client(timeout=35, headers={"Authorization": "Bearer " + get_settings().tavily_api_key}) as client:
            if brand == "WOW Skin Science" and queries == QUERIES:
                queries = (*queries, WOW_QUERY)
            for query in queries:
                response = client.post("https://api.tavily.com/search", json={
                    "query": query, "include_domains": [DOMAINS[brand]],
                    "max_results": 15, "search_depth": "basic",
                })
                response.raise_for_status()
                for item in response.json()["results"]:
                    row = classify(brand, item)
                    if row:
                        slug = re.sub(r"/\d+$", "", urlsplit(row["url"]).path).split("/")[-1]
                        rows.setdefault((row["kind"], slug.lower()), row)
    except httpx.HTTPError:
        return []
    return clean(list(rows.values()))


def clean(rows):
    unique = {}
    for row in rows:
        path = urlsplit(row["url"]).path.rstrip("/")
        slug = re.sub(r"/\d+$", "", path).split("/")[-1]
        if row["brand"] == "WOW Skin Science":
            slug = re.sub(r"-(mr|ur|as|hi|pa|or|te|gu|ml|ta|kn|bn)$", "", slug)
        key = row["brand"], row["kind"], slug
        if key not in unique or len(row["url"]) < len(unique[key]["url"]):
            unique[key] = row
    return list(unique.values())


def schema_types(html):
    types = set()
    def visit(value):
        if isinstance(value, list):
            for v in value:
                visit(v)
        if isinstance(value, dict):
            name = value.get("@type")
            for t in name if isinstance(name, list) else [name]:
                if t in ("Product", "FAQPage", "Article", "BlogPosting"):
                    types.add(t)
            for child in value.values():
                visit(child)
    for block in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', html, re.I | re.S):
        try:
            visit(json.loads(block))
        except ValueError:
            continue
    return sorted(types)


def audit(rows):
    """Inspect one representative product page per brand, without retaining page bodies."""
    key = get_settings().firecrawl_api_key
    if not key:
        return
    with httpx.Client(timeout=50, headers={"Authorization": "Bearer " + key}) as client:
        for brand in DOMAINS:
            products = [r for r in rows if r["brand"] == brand and r["kind"] == "Product"]
            if not products:
                continue
            row = next((r for r in products if "Hair serum" in r["topics"]), products[0])
            if not classify(brand, row):
                continue
            try:
                for delay in [0, 30]:
                    if delay:
                        time.sleep(delay)
                    res = client.post("https://api.firecrawl.dev/v2/scrape", json={
                        "url": row["url"], "formats": ["markdown", "rawHtml"], "onlyMainContent": False})
                    if res.status_code != 429:
                        break
                res.raise_for_status()
                data = res.json().get("data") or {}
                meta = data.get("metadata", {})
                if meta.get("statusCode") != 200 or not classify(brand, {**row, "url": meta.get("url") or row["url"]}):
                    continue
                md = data.get("markdown") or ""
                if len(md) < 300 or re.search("access denied|just a moment|verify you are human", md, re.I):
                    continue
                row["faq"] = "Detected" if re.search(r"(?im)^#{1,6} +(?:frequently asked questions|faqs?\b)", md) else "Not detected"
                if data.get("rawHtml"):
                    row["schema"] = ", ".join(schema_types(data["rawHtml"])) or "Not detected"
            except (httpx.HTTPError, ValueError):
                continue


def read_pages():
    path = exports.OUTPUT_DIR / "competitors.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        row["topics"] = row["topics"].split("; ")
    return rows


def save(rows):
    if not rows:
        return
    path = exports.OUTPUT_DIR / "competitors.csv"
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "topics": "; ".join(row["topics"])})
    tmp.replace(path)


def collect():
    if not get_settings().tavily_api_key:
        return {"status": "disabled"}
    old = read_pages()
    rows, missed = [], []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for brand, pages in zip(DOMAINS, pool.map(sample, DOMAINS)):
            if not pages:
                missed.append(brand)
                pages = [r for r in old if r["brand"] == brand]
            rows.extend(pages)
    save(rows)
    audit([r for r in rows if r["brand"] not in missed])
    save(rows)
    return {"pages": len(rows), "not_refreshed": missed}


if __name__ == "__main__":
    print(collect())
