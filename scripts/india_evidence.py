"""Bounded public India evidence sample. No AI answer text or user profiles stored."""
import json
from datetime import date
from pathlib import Path


import httpx

from app.config import get_settings
from app.constants import POOL_QUESTIONS
from app.pipeline.citations import domain

ROOT = Path("app/seed")
FORUMS = ["desidime.com", "indusladies.com", "forum.valuepickr.com", "indianbeautyforum.com",
          "onlytech.com", "technofino.in", "community.babycenter.in", "parenting.firstcry.com"]
SEARCHES = ["hair fall shampoo recommendations India?", "hair growth serum hair loss India?",
            "hard water hair fall Bangalore?", "postpartum hair fall after delivery?",
            "hair fall remedies thinning hair women India?"]


def collect(include_forums=True):
    cfg = get_settings()
    rows, threads = [], {}
    with httpx.Client(timeout=25) as client:
        for i in (0,2,3,4,6):
            q = POOL_QUESTIONS[i]["question"]
            try:
                response = client.get("https://serpapi.com/search.json", params={
                    "engine":"google","q":q,"gl":"in","hl":"en","api_key":cfg.serpapi_api_key})
                if not response.is_success or response.json().get("error"):
                    print("Search unavailable", response.status_code)
                    break
                overview = response.json().get("ai_overview") or {}
                if overview.get("page_token") and not overview.get("references"):
                    extra = client.get("https://serpapi.com/search.json", params={
                        "engine":"google_ai_overview","page_token":overview["page_token"],
                        "api_key":cfg.serpapi_api_key})
                    if extra.is_success:
                        overview = extra.json().get("ai_overview") or overview
                refs = sorted({r["link"] for r in overview.get("references",[]) if domain(r.get("link"))})
                rows.append(dict(question=q, links=refs, overview=bool(overview.get("text_blocks")),
                                 pending=bool(overview.get("page_token") and not refs)))
            except (ValueError,httpx.HTTPError):
                print("Search interrupted")
                break
        if rows:
            print("Searches, references",len(rows),[len(r["links"]) for r in rows])
            path = ROOT / "india_overviews.json"
            old = json.loads(path.read_text())["rows"] if path.exists() else []
            if not old or (len(rows)==5 and sum(bool(r["links"]) for r in rows) >= sum(bool(r["links"]) for r in old)):
                path.write_text(json.dumps(dict(day=date.today().isoformat(),rows=rows),indent=2))
        if not include_forums:
            return
        Path(".pytest_cache").mkdir(exist_ok=True)
        for q in SEARCHES:
            try:
                response = client.post("https://api.tavily.com/search",
                    headers={"Authorization":"Bearer "+cfg.tavily_api_key},
                    json={"query":q,"include_domains":FORUMS,"max_results":16,"search_depth":"basic"})
                if not response.is_success:
                    print("Discovery unavailable",response.status_code)
                    break
                for item in response.json()["results"]:
                    url = item["url"].split("#")[0]
                    if domain(url) and any(domain(url)==d or domain(url).endswith("."+d) for d in FORUMS):
                        threads[url] = item["title"]
            except (ValueError,httpx.HTTPError):
                break
        Path(".pytest_cache/india_candidates.json").write_text(json.dumps(threads))
        print("Candidate titles",len(threads))


if __name__ == "__main__":
    collect()
