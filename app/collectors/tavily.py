"""Discover public thread titles through Tavily. Never infer post dates from crawl time."""
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx

from app.collectors.base import RawSignal
from app.config import get_settings

FORUMS = {
    "parenting.firstcry.com": "/qna/q/",
    "indusladies.com": "/community/threads/",
    "hairlosstalk.com": "/interact/threads/",
    "hairrestorationnetwork.com": "/topic/",
    "mumsnet.com": "/talk/",
    "forums.longhaircommunity.com": "/showthread.php",
    "desidime.com": "/discussions/",
}
QUERIES = (
    "which shampoo for hair fall India recommendations?",
    "hair growth serum India which serum works?",
    "does rosemary oil help hair growth?",
    "how to reduce hair shedding after washing?",
    "postpartum hair loss what helped?",
    "hard water causing hair loss?",
    "dandruff shampoo hair shedding advice?",
    "does biotin help thinning hair?",
    "hair loss after weight loss will it grow back?",
    "hair loss iron ferritin supplements regrowth?",
    "how often wash hair thinning shedding shampoo?",
    "hair growth scalp massage does it work?",
    "onion juice for hair loss anyone tried?",
    "how long does minoxidil shedding last?",
    "hair thinning crown women what helps?",
    "does stress cause hair loss regrowth?",
    "postpartum hair shedding when did yours stop?",
    "hair loss after giving birth hair falling out baby",
    "any recommendations shampoo for thinning hair volume?",
    "best shampoo for fine thinning hair conditioner?",
    "which hair growth serum actually worked for you?",
    "anyone tried rosemary water oil hair regrowth results?",
    "hair loss after losing weight anyone else shedding?",
    "hair loss and low ferritin how long before regrowth?",
    "hair shedding after covid when did it stop?",
    "hair loss perimenopause thinning hair anyone?",
    "hair falling out after stopping pill?",
    "hair loss PCOS thinning hair what helped?",
    "does washing hair every day cause hair loss?",
    "hair shedding shampoo wash day normal amount?",
    "hair loss after moving hard water shower filter?",
    "itchy scalp shedding dandruff hair loss shampoo?",
    "hair shedding in autumn seasonal hair loss anyone?",
    "hair loss after bleaching breakage or shedding?",
    "anyone tried caffeine shampoo for hair loss?",
    "does castor oil help hair growth?",
    "how long to see minoxidil results hair regrowth?",
    "minoxidil foam vs liquid hair irritation?",
    "does stopping minoxidil cause hair loss?",
    "anyone tried hair loss supplements vitamins for thinning hair?",
    "hair loss normal how many hairs a day shedding?",
    "hair loss from tight ponytail traction alopecia?",
    "hair loss in india bangalore water hair fall?",
    "Indian women hair fall hair oil shampoo suggestions?",
)


def relevant(title):
    if re.match(r"(home )?remedies for (baldness/)?hair loss\b", title, re.I):
        return True
    if re.search(r"lash|eyebrow|beard|weight loss injections and regretted", title, re.I):
        return False
    return ("?" in title or "help" in title.lower() or "please suggest" in title.lower()) and bool(re.search(
        r"loss|fall|thinn|shed|grow|regrow|scalp|dandruff|minoxidil|biotin|hairline|"
        r"hard water|nizoral|ketoconazole|hair do you lose|rosemary|bald|alopecia", title, re.I
    ))


def parse_result(item, query):
    url = (item.get("url") or "").split("#")[0]
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    if parts.scheme != "https" or host not in FORUMS or not parts.path.startswith(FORUMS[host]):
        return None
    title = re.split(r" \| | - (?:Mumsnet|HairLossTalk|Hair Restoration|DesiDime)", item.get("title") or "", flags=re.I)[0].strip()
    title = title.split(" – FirstCry Parenting")[0].strip()
    if host == "parenting.firstcry.com" and re.search(r"baby|child|daughter|son\b|infant", title, re.I):
        return None
    if not relevant(title):
        return None
    posted = None
    if item.get("published_date"):
        try:
            dt = datetime.fromisoformat(item["published_date"])
            posted = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    signal = RawSignal(source="tavily", title=title, url=url, query=query, created_utc=posted)
    return signal if signal.is_question else None


def enrich_dates(rows):
    """Read the first public post timestamp only. Do not retain page text."""
    pending = [r for r in rows if not r.created_utc and r.url and
               urlsplit(r.url).hostname in {"www.mumsnet.com", "mumsnet.com"}
               and "?" not in r.url]
    headers = {"Authorization": "Bearer " + get_settings().tavily_api_key}
    with httpx.Client(headers=headers, timeout=45) as client:
        for start in range(0, len(pending), 10):
            batch = {r.url: r for r in pending[start:start+10]}
            result = client.post("https://api.tavily.com/extract",
                                 json={"urls": list(batch), "extract_depth": "basic"})
            result.raise_for_status()
            for item in result.json()["results"]:
                if item["url"] in batch:
                    batch[item["url"]].created_utc = first_post(item.get("raw_content") or "")


def first_post(text):
    match = re.search(r"\b(\d{2}/\d{2}/\d{4}) \d{2}:\d{2}\b", text)
    if match:
        try:
            day = datetime.strptime(match[1], "%d/%m/%Y").replace(tzinfo=timezone.utc)
            if day <= datetime.now(timezone.utc):
                return day
        except ValueError:
            pass
    return None


def fetch():
    headers = {"Authorization": "Bearer " + get_settings().tavily_api_key}
    found = {}
    with httpx.Client(headers=headers, timeout=30) as client:
        for query in QUERIES:
            response = client.post("https://api.tavily.com/search", json={
                "query": query, "include_domains": list(FORUMS),
                "search_depth": "basic", "max_results": 20,
            })
            response.raise_for_status()
            for item in response.json()["results"]:
                signal = parse_result(item, query)
                if signal:
                    found.setdefault(signal.url, signal)
    return list(found.values())
