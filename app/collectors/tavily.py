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
    "desidime.com": "/discussions/",
    "hairlosstalk.com": "/interact/threads/",
    "mumsnet.com": "/talk/",
    "forums.longhaircommunity.com": "/showthread.php",
}

# India-first, commercially actionable questions. Prescription-drug topics
# (minoxidil, finasteride, ketoconazole, mounjaro) are deliberately excluded
# because they are not content opportunities for a cosmetics brand.
QUERIES = (
    "which shampoo for hair fall India recommendations?",
    "best anti hair fall shampoo under 500 India",
    "hair growth serum India which serum actually works?",
    "rosemary oil for hair growth does it work India?",
    "onion oil hair fall India did it work for you?",
    "how to reduce hair shedding after washing India?",
    "hard water causing hair fall Bangalore Mumbai?",
    "best shampoo for dandruff and hair fall India?",
    "does biotin help thinning hair women India?",
    "hair fall after weight loss will it grow back India?",
    "how often wash hair thinning shedding shampoo India?",
    "hair growth scalp massage does it work?",
    "hair fall after covid when did it stop India?",
    "hair fall perimenopause thinning hair women?",
    "does washing hair every day cause hair fall?",
    "hair shedding shampoo wash day normal amount India?",
    "itchy scalp shedding dandruff best shampoo India?",
    "seasonal hair shedding autumn monsoon India?",
    "hair loss after bleaching breakage or shedding?",
    "anyone tried caffeine shampoo for hair fall?",
    "does castor oil help hair growth India?",
    "hair growth oil India which oil is best?",
    "best conditioner for thinning hair India?",
    "hair fall after pregnancy India what helped?",
    "rice water for hair growth India did it work?",
    "best hair mask for hair fall India?",
    "Pilgrim hair growth serum review India?",
    "Minimalist hair fall serum review India?",
    "Mamaearth anti hair fall shampoo review India?",
    "best hair fall shampoo for men India?",
    "hair thinning crown women what helps India?",
    "does stress cause hair fall regrow India?",
    "baal jhadna kaise roke shampoo oil?",
    "hair fall ke liye best shampoo under 500?",
    "hair fall after stopping birth control pills?",
    "tight ponytail hair loss will it grow back?",
    "best shampoo for hair fall and dandruff India?",
    "hair growth serum vs oil which is better India?",
    "does keratin treatment cause hair fall?",
    "hair fall after smoothing treatment did yours stop?",
)


# Prescription / medical-drug topics are not content opportunities for a
# cosmetics brand, so they are excluded at the source.
MEDICAL_EXCLUDE = re.compile(
    r"\b(minoxidil|finasteride|dutasteride|spironolactone|ketoconazole|nizoral|"
    r"mounjaro|wegovy|ozempic|oral minoxidil|topical finasteride|derma ?rolling?|"
    r"finpecia|tugain|propecia|rostox|rogaine|steroid|testosterone|capsaicin|ferritin|stem cells|ds 15)\b",
    re.I,
)


def relevant(title):
    if re.match(r"(home )?remedies for (baldness/)?hair loss$", title, re.I):
        return True
    if not re.search(r"hair|scalp|dandruff|shampoo|alopecia|bald|seasonal shed|hard water|thinning",title,re.I):
        return False
    if re.search(r"\b(psoriasis|eczema|cryotherapy|chemotherapy|transplant|age spots?|hair removal|laser)\b",title,re.I):
        return False
    if MEDICAL_EXCLUDE.search(title):
        return False
    if re.search(r"lash|eyebrow|beard|weight loss injections and regretted", title, re.I):
        return False
    if re.search(r"hair (regrowth serums|thickening product recommendations)|products that actually work.*hair thinning|very fine hair and breakage|rapid hair shedding", title, re.I):
        return True
    return ("?" in title or "help" in title.lower() or "please suggest" in title.lower()) and bool(re.search(
        r"thin hair|loss|fall|thinn|shed|grow|regrow|scalp|dandruff|hairline|"
        r"hard water|rosemary|bald|alopecia|shampoo|serum|hair oil|hair mask|conditioner|fine hair|hair so matted", title, re.I
    ))


def parse_result(item, query):
    url = (item.get("url") or "").split("#")[0]
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    if parts.scheme != "https" or host not in FORUMS or not parts.path.startswith(FORUMS[host]):
        return None
    title = re.split(
        r" \| | - (?:Mumsnet|HairLossTalk|Hair Restoration|DesiDime|Reddit|India)",
        item.get("title") or "", flags=re.I,
    )[0].strip()
    title = title.split(" – FirstCry Parenting")[0].strip()
    title = title.split(" : ")[0].strip()
    if host == "parenting.firstcry.com" and "hair fall of me" not in title.lower() and re.search(r"baby|child|daughter|son\b|infant", title, re.I):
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
                "time_range": "year",  # prefer discussions from the last 12 months
            })
            response.raise_for_status()
            for item in response.json()["results"]:
                signal = parse_result(item, query)
                if signal:
                    found.setdefault(signal.url, signal)
    return list(found.values())
