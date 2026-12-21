"""Validate reviewer-facing outputs without a database or provider calls."""
import csv
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from app.constants import BRANDS, POOL_QUESTIONS


def check(root=Path("output")):
    def require(condition, message):
        if not condition:
            raise ValueError(message)

    def read(name, columns):
        with (root / name).open(encoding="utf-8-sig", newline="") as f:
            rows = csv.DictReader(f)
            require(rows.fieldnames == columns.split(), name+" header mismatch")
            return list(rows)

    groups = read("questions.csv", "group_id question mentions latest_date example_urls")
    require(len(groups)==30, "Need exactly 30 groups")
    for field in ("question","group_id"):
        require(len({g[field].strip().casefold() for g in groups if g[field].strip()})==30, "Duplicate or missing "+field)
    urls = set()
    for g in groups:
        require(int(g["mentions"])>0,"Missing mentions")
        if g["latest_date"]:
            date.fromisoformat(g["latest_date"])
        for u in g["example_urls"].split(";"):
            require(urlsplit(u).scheme=="https" and urlsplit(u).hostname, "Missing HTTPS source")
            urls.add(u)
    sov = read("share_of_voice.csv","run_date model brand answers_mentioning total_questions")
    html = (root/"dashboard.html").read_text(encoding="utf8")
    data = json.loads(html.split("const data=",1)[1].split(", $=id",1)[0])
    answers = data["answers"]
    require(len(answers)>0,"No live answers")
    require(len({(a["date"],a["model"],a["question"]) for a in answers})==len(answers),"Duplicate answers")
    require(len(sov)==len({(a["date"],a["model"]) for a in answers})*len(BRANDS),"Incomplete CSV")
    seen=set()
    for r in sov:
        key=(r["run_date"],r["model"],r["brand"])
        require(key not in seen and key[2] in BRANDS and key[1]!="offline-stub","Invalid benchmark row")
        seen.add(key)
        sample=[a for a in answers if (a["date"],a["model"])==key[:2]]
        require(len(sample)==int(r["total_questions"])>0,"Denominator mismatch")
        require(sum(key[2] in a["brands"] for a in sample)==int(r["answers_mentioning"]),"Mention mismatch")
    latest=max(a["date"] for a in answers)
    for m in {a["model"] for a in answers if a["date"]==latest}:
        require({a["question"] for a in answers if a["date"]==latest and a["model"]==m}==
                {q["question"] for q in POOL_QUESTIONS}, "Incomplete fixed pool for "+m)
    files = sorted((root/"content").glob("*.md"))
    require(len(files)==3,"Expected three drafts")
    for f in files:
        body=f.read_text(encoding="utf-8-sig")
        group=next((g for g in groups if f.stem.endswith(g["group_id"])),None)
        require(group and any(url in body for url in group["example_urls"].split(";")),f.name+" lacks matching thread")
        require(not re.search(r"\b(cures?|guarantees?|regrows?|reverses hair loss|stops hair fall)\b",
                              re.sub(r"https?://\S+", "", body),re.I),f.name+" needs claim review")
    require((root/"Pilgrim-GEO-Assessment.pdf").read_bytes().startswith(b"%PDF"),"Missing PDF")
    return dict(groups=len(groups),recurring=sum(int(g["mentions"])>1 for g in groups),
                dated=sum(bool(g["latest_date"]) for g in groups),sources=len(urls),
                domains=dict(Counter(urlsplit(u).hostname for u in urls)),drafts=len(files),
                benchmark_rows=len(sov),live_answers=len(answers),latest=latest)


if __name__=="__main__":
    print(json.dumps(check(),indent=2))
