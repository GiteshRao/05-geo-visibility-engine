"""Read-only evaluation of a dashboard snapshot."""
import json
from pathlib import Path
from app.constants import POOL_QUESTIONS
from app.pipeline.brands import detect_brands
from app.pipeline.citations import domain

# Expected brand mentions, including deliberately ambiguous common nouns.
CASES = [
    ("Pilgrim hair serum", {"Pilgrim"}),
    ("DISCOVERPILGRIM.com", {"Pilgrim"}),
    ("Minimalist and Mamaearth", {"Minimalist", "Mamaearth"}),
    ("Try BeMinimalist or Mama Earth", {"Minimalist", "Mamaearth"}),
    ("The Derma Co vs Plum Goodness", {"The Derma Co", "Plum"}),
    ("dermaco and WOW Skin Science", {"The Derma Co", "WOW Skin Science"}),
    ("wowskinscience.com or thedermaco.com", {"WOW Skin Science", "The Derma Co"}),
    ("Plum shampoo", {"Plum"}),
    ("Pilgrim, Pilgrim and PILGRIM", {"Pilgrim"}),
    ("Pilgrimage and plumbing", set()),
    ("A minimalist routine with plum oil", set()),
    ("A pilgrim visiting a shrine", set()),
    ("Try WOW's onion shampoo", {"WOW Skin Science"}),
    ("The Derma-Co shampoo", {"The Derma Co"}),
    ("No product recommendations", set()),
]


def ratio(a, b):
    return f"{a/b:.1%}" if b else "N/A"


def evaluate_snapshot(data):
    pool = {q["question"] for q in POOL_QUESTIONS}
    answers = data["answers"]
    dates = sorted({a["date"] for a in answers} | set(data["sov"]["dates"]))
    models = sorted({a["model"] for a in answers} | set(data["sov"]["models"]))
    sets = {d: {} for d in dates}
    for a in answers:
        if a["question"] in pool and a["answer"].strip():
            sets[a["date"]][a["model"],a["question"]] = set(a["brands"])
    now = sets[dates[-1]] if dates else {}
    prev = sets[dates[-2]] if len(dates)>1 else {}
    pairs = now.keys() & prev.keys()
    same = sum(now[k]==prev[k] for k in pairs)
    shared = sum(len(now[k]&prev[k]) for k in pairs)
    union = sum(len(now[k]|prev[k]) for k in pairs)
    groups = data["questions"][:30]
    urls = {u for g in groups for u in g["urls"] if domain(u)}
    hosts = sorted({domain(u) for u in urls})
    overview = json.loads((Path(__file__).parent/"seed"/"india_overviews.json").read_text())
    for row in overview["rows"]:
        row["links"] = [link for link in row["links"] if domain(link)]
    refs = [link for row in overview["rows"] for link in row["links"]]
    metrics = []

    def metric(label, n, total, note):
        metrics.append(dict(metric=label, count=n, denominator=total, rate=ratio(n,total), note=note))

    metric("Answer coverage",len(now),len(models)*len(pool),"Latest date · fixed question pool")
    metric("Brand agreement",same,len(pairs),"Identical sets on matched questions")
    metric("Positive overlap",shared,union,"Shared mentions divided by the union")
    metric("Recurring groups",sum(g["mentions"]>1 for g in groups),len(groups),"Top groups with multiple threads")
    metric("Dated groups",sum(bool(g["latest_date"]) for g in groups),len(groups),"At least one recorded date")
    metric("Unaided citations",sum(any(domain(u) for u in a["citations"]) for a in answers),len(answers),"Answers with HTTPS sources, all dates")
    metric("Google AI Overviews with references",sum(bool(r["links"]) for r in overview["rows"]),len(overview["rows"]),"India sample including unresolved searches")
    metric("Draft traceability",sum(any(u in d["markdown"] for u in g["urls"]) for d in data["drafts"]
           for g in data["questions"] if g["group_id"]==d["group_id"]),len(data["drafts"]),"Draft links to its source group")
    found = [(set(detect_brands(text)),truth) for text,truth in CASES]
    tp = sum(len(a&b) for a,b in found)
    pred = sum(len(a) for a,b in found)
    gold = sum(len(b) for a,b in found)
    metric("Development precision",tp,pred,"Correct predictions / predicted mentions")
    metric("Development recall",tp,gold,"Correct predictions / labelled mentions")
    metric("Development F1",2*tp,pred+gold,"Micro average on synthetic development cases")
    return dict(metrics=metrics, dates=dates[-2:], hosts=hosts, sources=len(urls),
                empty=sum(not (now[k]|prev[k]) for k in pairs),
                overview=overview, references=len(refs), domains=len({domain(u) for u in refs}),
                cases=len(CASES), changes=[dict(model=m,question=q,before=sorted(prev[m,q]),
                after=sorted(now[m,q])) for m,q in sorted(pairs) if prev[m,q]!=now[m,q]])
