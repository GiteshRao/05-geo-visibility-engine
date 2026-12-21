"""Rank editorial topics by matched evidence, separately from forum group ranking."""
import csv
import re
from datetime import date
from urllib.parse import urlsplit

from sqlalchemy import select

from app.models import AiAnswer, AiRun, Signal, SignalGroupMap

# Specific subjects take precedence over generic product words.
RULES = [
    ("Oil vs serum", r"oil.*serum|serum.*oil", "Comparison"),
    ("Postpartum shedding", r"post\s*partum|after (?:pregnancy|delivery|giving birth)|प्रसव", "FAQ"),
    ("Hard water", r"hard water|water softener|खारा पानी", "Explainer"),
    ("Weight loss and shedding", r"weight loss|losing weight|weight reduction", "FAQ"),
    ("Dandruff shampoo", r"dandruff|flaky scalp|डैंड्रफ|रूसी", "Buying guide"),
    ("Rosemary oil", r"rosemary|रोजमेरी", "Explainer"),
    ("Onion oil", r"onion|प्याज", "Explainer"),
    ("Rice water", r"rice water", "FAQ"),
    ("Minoxidil", r"minoxidil|rogaine", "Expert Q&A"),
    ("Biotin", r"biotin", "Expert Q&A"),
    ("Vitamins and hair fall", r"vitamin|supplement|विटामिन", "Expert Q&A"),
    ("Washing and shedding", r"wash(?:ing)?\b|shampooing|wash day", "FAQ"),
    ("Hair growth serums", r"serum|सीरम", "Comparison"),
    ("Hair fall shampoo", r"shampoo|शैम्पू|शैंपू", "Buying guide"),
    ("Hair masks", r"hair mask", "Buying guide"),
    ("Hair oils", r"\boil(?:s|ing)?\b|तेल", "Comparison"),
    ("Crown thinning", r"\bcrown\b", "Expert Q&A"),
    ("Derma rolling", r"derma\s*roll", "Expert Q&A"),
    ("Thinning hair", r"thinning|thin hair", "Explainer"),
    ("Home hair care", r"naturally|at home|home remed|gharelu|घरेलू", "FAQ"),
    ("Hair fall in women", r"\bwom[ae]n\b|female|महिला", "Expert Q&A"),
]


def topic(text):
    return next((name for name, pattern, _ in RULES if re.search(pattern, text, re.I)), None)


def rank(db, search_path, today=None):
    today = today or date.today()
    day = db.scalar(select(AiRun.run_date).join(AiAnswer).where(
        AiRun.model != "offline-stub", AiRun.status.in_(["success", "partial"])
    ).order_by(AiRun.run_date.desc()).limit(1))
    if not day:
        return []
    answers = db.scalars(select(AiAnswer).join(AiRun).where(
        AiRun.run_date == day, AiRun.model != "offline-stub",
        AiRun.status.in_(["success", "partial"])
    ).order_by(AiAnswer.id)).all()
    threads = {}
    for s in db.scalars(select(Signal).join(SignalGroupMap).where(Signal.source == "tavily")):
        url = urlsplit(s.url or "")
        if url.scheme == "https" and url.hostname:
            key = (url.hostname, url.path.rstrip("/"), url.query if url.path.endswith(".php") else "")
            threads[key] = s
    searches = {}
    if search_path.is_file():
        with search_path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                text = " ".join(row["suggestion"].split())
                searches[text.casefold()] = text
    result = []
    for name, _, fmt in RULES:
        rows = [a for a in answers if topic(a.question) == name]
        if not rows:
            continue
        posts = [s for s in threads.values() if topic(s.title) == name]
        terms = sorted(t for t in searches.values() if topic(t) == name)
        latest = max((s.created_utc.date() for s in posts if s.created_utc and
                      s.created_utc.date() <= today), default=None)
        brands = [set(a.brands_mentioned or []) for a in rows]
        competitors = sum(bool(b - {"Pilgrim"}) for b in brands)
        pilgrim = sum("Pilgrim" in b for b in brands)
        points = {
            "forum_points": round(25 * min(len(posts) / 3, 1), 1),
            "search_points": 4 * min(len(terms), 5),
            "competitor_points": round(20 * competitors / len(rows), 1),
            "gap_points": round(20 * (1 - pilgrim / len(rows)), 1),
            "recency_points": round(15 * 0.5 ** ((today - latest).days / 365), 1) if latest else 0,
        }
        score = round(sum(points.values()), 1)
        result.append(dict(
            topic=name, score=score, priority="High" if score >= 65 else "Medium" if score >= 40 else "Low",
            format=fmt, run_date=day, questions=list(dict.fromkeys(a.question for a in rows)),
            answers=len(rows), competitors=competitors, pilgrim=pilgrim,
            brands=sorted(set.union(*brands) - {"Pilgrim"}), threads=len(posts), suggestions=len(terms),
            latest=latest.isoformat() if latest else "", urls=sorted(s.url for s in posts),
            terms=terms, **points,
        ))
    return sorted(result, key=lambda r: (-r["score"], r["topic"]))


def export_ranking(rows, path):
    if not rows:
        return
    with path.open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        for row in rows:
            writer.writerow({k: "; ".join(v) if isinstance(v, list) else v for k, v in row.items()})
