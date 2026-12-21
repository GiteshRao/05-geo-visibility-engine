"""Executive assessment built from the same snapshot as the live dashboard."""
from collections import Counter
from datetime import date
from urllib.parse import urlsplit

from app.pipeline.citations import domain, owner


def rate(n, total):
    return f"{100*n/total:.1f}%" if total else "N/A"


def first_pass(advanced):
    rows = {}
    for r in sorted(advanced["rows"], key=lambda a:a["date"]):
        rows.setdefault((r["question"],r["model"],r["mode"]),r)
    pilots = list(dict.fromkeys(m for _,m,_ in rows if m.startswith(("gemini:","groq:"))))[:2]
    groups = []
    for segment in ("Unbranded","Branded"):
        for mode in ("Unaided","Web-assisted"):
            items = [r for r in rows.values() if r["segment"]==segment and r["mode"]==mode]
            hits = sum(any(p["brand"]=="Pilgrim" for p in r["picks"]) for r in items)
            groups.append(dict(segment=segment,mode=mode,total=len(items),hits=hits,rate=rate(hits,len(items))))
    categories = []
    for category in dict.fromkeys(r["category"] for r in advanced["catalog"]):
        items = [r for r in rows.values() if r["category"]==category and r["segment"]=="Unbranded"
                 and r["mode"]=="Unaided"]
        counts = Counter()
        labels = {}
        for row in items:
            brands = {}
            for pick in row["picks"]:
                name = pick["brand"]
                labels.setdefault(name.casefold(),name)
                brands[name.casefold()] = 1
            counts.update(brands)
        top = max(counts.values(),default=0)
        leaders = sorted(labels[b] for b,n in counts.items() if n==top)
        label = ("No picks" if items else "Pending") if not leaders else (
            leaders[0] if len(leaders)==1 else f"{len(leaders)} brands tied")
        categories.append(dict(category=category,total=len(items),leader=label,top=top,hits=counts["pilgrim"]))
    complete = sum(len(pilots)==2 and all((r["question"],m,mode) in rows for m in pilots
                   for mode in ("Unaided","Web-assisted")) for r in advanced["catalog"])
    return dict(complete=complete,target=len(advanced["catalog"]),groups=groups,categories=categories,
                responses=len(rows))


def assess(data):
    days = data["monitor"]["days"]
    latest = next((r for r in days if "visibility" in r),{})
    v = latest.get("visibility",{})
    day = latest.get("date")
    answers = [r for r in data["answers"] if r["date"]==day]
    brands = sorted(v.get("brands",[]),key=lambda b:-b["hits"])
    own = next((b for b in brands if b["name"]=="Pilgrim"),None)
    rivals = [b for b in brands if b["name"]!="Pilgrim"]
    lead = "Awaiting a live haircare benchmark"
    trend = "A second comparable run is needed to measure change."
    if own and rivals:
        gap = round(rivals[0]["rate"]-own["rate"],1)
        if gap>0:
            lead = f"{rivals[0]['name']} led Pilgrim by {gap:g} percentage points"
        elif gap<0:
            lead = f"Pilgrim led the nearest competitor by {-gap:g} percentage points"
        else:
            lead = "Pilgrim tied the highest competitor mention rate"
        if own["delta"] is not None:
            change = "was unchanged" if own["delta"] == 0 else f"changed by {own['delta']:+g} percentage points"
            trend = f"Pilgrim {change} vs {v['previous']} across {v['pairs']} matching model and question pairs."
    models = []
    for m in sorted({r["model"] for r in answers}):
        sample = [r for r in answers if r["model"]==m]
        models.append(dict(name=m,n=len(sample),hits=sum("Pilgrim" in r["brands"] for r in sample)))
    links = Counter(domain(u) for r in answers for u in r["citations"] if domain(u))
    assisted = data["citations"]["rows"]
    cday = max((r["date"] for r in assisted),default=None)
    runs = [r for r in assisted if r["date"]==cday]
    cited = [l for r in runs for l in r["links"]]
    matched = [l for l in cited if l["matched"]]
    sites = Counter(l["domain"] for l in matched)
    sources = [dict(site=k,n=n,url=next(l["url"] for l in matched if l["domain"]==k))
               for k,n in sites.most_common(4)]
    citations = dict(day=cday,n=len(runs),links=len(cited),matched=len(matched),sources=sources,
                     offered=sum(any(owner(domain(u))=="Pilgrim" for u in r["candidates"]) for r in runs),
                     picked=sum(any(l["brand"]=="Pilgrim" for l in r["links"]) for r in runs))
    recurring = [r for r in data["questions"] if r["mentions"]>1 and any(domain(u) for u in r["urls"])]
    drafts = {r["group_id"]:r for r in data["drafts"]}
    topics = []
    for q in recurring[:3]:
        url = next(u for u in q["urls"] if domain(u))
        draft = drafts.get(q["group_id"])
        topics.append(dict(question=q["question"],mentions=q["mentions"],latest=q["latest_date"],
                           url=url,site=urlsplit(url).hostname,draft=draft["title"] if draft else "Draft needed"))
    actions = []
    for o in data["opportunities"][:3]:
        tags = data["studio"]["tags"].get(o["topic"],[o["topic"]])
        pages = [p for p in data["websites"] if p["brand"]=="Pilgrim" and p["kind"]=="Article"
                 and any(t in p["topics"] or t.lower() in p["title"].lower() for t in tags)]
        if o["topic"]=="Hair fall shampoo":
            pages = [p for p in data["websites"] if p["brand"]=="Pilgrim" and p["kind"]=="Article"
                     and "hair fall control routine" in p["title"].lower()] + pages
        page = next((p for p in pages if owner(domain(p["url"]))=="Pilgrim"), None)
        task = {"Postpartum shedding":"Review the postpartum FAQ with a qualified reviewer before publication.",
                "Dandruff shampoo":"Add a wash-day FAQ comparing shampoo choices by scalp comfort.",
                "Hair fall shampoo":"Explain breakage versus shedding and clarify what shampoo can do."}.get(
                o["topic"],"Prepare a "+o["format"].lower()+" addressing the top buyer question.")
        actions.append(dict(topic=o["topic"],score=o["score"],suggestions=o["suggestions"],
                            threads=o["threads"],question=o["questions"][0],task=task,page=page))
    return dict(created=date.today().isoformat(),day=day,total=len(answers),questions=len(set(r["question"] for r in answers)),
                lead=lead,trend=trend,brands=brands,own=own,models=models,native=links.most_common(4),
                citations=citations,topics=topics,actions=actions,pilot=first_pass(data["advanced"]),
                groups=len(data["questions"]),drafts=len(drafts),schedule=data["monitor"]["schedule"])
