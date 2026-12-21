"""India search discovery and public forum date lookups."""
import csv
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select

from app.config import get_settings
from app.models import Signal

logging.getLogger("httpx").addFilter(lambda record: "serpapi.com" not in record.getMessage())
logging.getLogger("httpcore.http11").addFilter(lambda record: "api_key=" not in record.getMessage())

TOPICS = {
    "Shampoo": ("best shampoo for hair fall India", "anti hair fall shampoo under 500 India", "dandruff and hair fall shampoo India"),
    "Serums": ("hair growth serum India", "Pilgrim vs Minimalist hair growth serum", "hair growth serum for women India"),
    "Water & weather": ("hard water hair fall Bangalore", "hair fall in monsoon Mumbai", "hard water hair loss Delhi"),
    "Oils": ("rosemary oil for hair growth India", "onion oil for hair fall India"),
    "Hair shedding": ("postpartum hair fall India", "hair fall after weight loss India"),
    "Hindi & Hinglish": ("baal jhadna kaise roke", "बाल झड़ने के कारण", "hair fall ke liye best shampoo"),
}
SEARCHES = tuple(q for queries in TOPICS.values() for q in queries)


def search_india(path=Path("output/india_search.csv"), *, expand=False):
    rows = set()
    cached = set()
    if expand and path.exists():
        with path.open(encoding="utf8") as f:
            for row in csv.DictReader(f):
                cached.add(row["search"])
                rows.add((row["search"], row["type"], row["suggestion"], row["source_url"]))
    with httpx.Client(timeout=30) as client:
        for query in SEARCHES:
            if query in cached:
                continue
            try:
                r = client.get("https://serpapi.com/search.json", params={
                    "engine": "google", "gl": "in", "hl": "hi" if query.startswith("बाल") else "en",
                    "q": query, "api_key": get_settings().serpapi_api_key,
                })
            except httpx.HTTPError:
                raise RuntimeError("SerpAPI request failed") from None
            if not r.is_success:
                raise RuntimeError(f"SerpAPI HTTP {r.status_code}")
            data = r.json()
            if "error" in data:
                raise RuntimeError("SerpAPI returned an error")
            for kind, field in (("related_questions", "question"), ("related_searches", "query")):
                for item in data.get(kind) or []:
                    text = (item.get(field) or "").strip()
                    if text and text[0] not in "=+-@":
                        rows.add((query, kind, text, item.get("link") or ""))
    if rows:
        path.parent.mkdir(exist_ok=True, parents=True)
        temp = path.with_suffix(".tmp")
        with temp.open("w", encoding="utf8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["search", "type", "suggestion", "source_url"])
            writer.writerows(sorted(rows))
        temp.replace(path)
    return len(rows)


def start_date(markdown):
    match = re.search(r"Start date\s*\[?([A-Z][a-z]{2} \d{1,2}, \d{4})", markdown)
    if match:
        try:
            dt = datetime.strptime(match[1], "%b %d, %Y").replace(tzinfo=timezone.utc)
            if dt <= datetime.now(timezone.utc):
                return dt
        except ValueError:
            pass
    return None


def eligible(url):
    parts = urlsplit(url or "")
    return (parts.scheme == "https" and parts.netloc in {"www.hairlosstalk.com", "hairlosstalk.com"}
            and parts.path.startswith("/interact/threads/"))


def fill_dates(db, limit=10):
    pending = db.scalars(select(Signal).where(
        Signal.source == "tavily", Signal.created_utc.is_(None),
        Signal.url.like("%hairlosstalk.com/interact/threads/%")
    ).order_by(Signal.id.desc()))
    rows = [row for row in pending if eligible(row.url)][:limit]
    count = 0
    with httpx.Client(timeout=45, headers={
        "Authorization": "Bearer " + get_settings().firecrawl_api_key
    }) as client:
        for row in rows:
            for delay in (0, 30, 65):
                if delay:
                    time.sleep(delay)
                response = client.post("https://api.firecrawl.dev/v2/scrape", json={
                    "url": row.url, "formats": ["markdown"], "onlyMainContent": False
                })
                if response.status_code != 429:
                    break
            response.raise_for_status()
            data = response.json().get("data") or {}
            if data.get("metadata", {}).get("statusCode") != 200:
                continue
            dt = start_date(data.get("markdown") or "")
            if dt:
                row.created_utc = dt
                db.commit()
                count += 1
    return count
