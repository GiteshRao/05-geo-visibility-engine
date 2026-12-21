"""Offline evaluation of the committed assessment. Run from the repository root."""
import csv
import json
from pathlib import Path

from app.constants import BRANDS
from app.pipeline.brands import detect_brands
from scripts.assessment_check import check

from app.evaluation import CASES


def evaluate():
    audit = check()
    seed = json.loads(Path("app/seed/assessment.json").read_text(encoding="utf8"))
    runs = {r["id"]: r["run_date"] for r in seed["ai_runs"]}
    dates = sorted(set(runs.values()))
    models = sorted({r["model"] for r in seed["ai_runs"]})
    pool = {q["question"] for q in seed["pool_questions"] if q["active"]}
    pairs = [(m, q) for m in models for q in sorted(pool)]
    expected = {(d, m, q) for d in dates for m, q in pairs}
    answers = seed["ai_answers"]
    observed = {}
    for a in answers:
        key = runs[a["run_id"]], a["model"], a["question"]
        if key in observed or not a["answer_text"].strip():
            raise ValueError("Duplicate or blank answer")
        observed[key] = set(detect_brands(a["answer_text"] + " " + " ".join(a["citations"] or [])))
    if set(observed) != expected or len(dates) < 2:
        raise ValueError("Incomplete paired benchmark")
    with open("output/share_of_voice.csv", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        hits = sum(r["brand"] in observed[r["run_date"], r["model"], q] for q in pool)
        if hits != int(r["answers_mentioning"]) or len(pool) != int(r["total_questions"]):
            raise ValueError("Recomputed count differs from export")
    old, new = dates[-2:]
    matched = [(observed[old,m,q], observed[new,m,q]) for m,q in pairs]
    n = len(matched)
    same = sum(a == b for a,b in matched)
    positive = sum(bool(a | b) for a,b in matched)
    shared = sum(len(a & b) for a,b in matched)
    union = sum(len(a | b) for a,b in matched)
    cited = sum(bool(a["citations"]) for a in answers)
    sample = json.loads(Path("app/seed/india_overviews.json").read_text())
    refs = [u for row in sample["rows"] for u in row["links"]]
    pending = sum(row["pending"] for row in sample["rows"])
    lines = [
        "# Pilgrim GEO evaluation", "",
        "Offline assessment of the committed snapshot. Reproduce with `python -m scripts.evaluate`.",
        "", "## Operational checks", "",
        "Run `python -m pytest -q` separately. The scheduler test advances the weekly job three times with a controlled offline feed. "
        "The expected database counts are 2, 3, 3. This exercises the scheduler and collector with downstream steps isolated.",
        "", "## Benchmark reliability", "",
        f"- {len(observed)}/{len(expected)} distinct nonblank answers across {len(pool)} questions, {len(models)} models and {len(dates)} dates.",
        f"- {len(rows)}/{len(rows)} exported brand counts and denominators matched the recomputed values.",
        f"- {cited}/{len(answers)} answers carried citation metadata. Assisted citation experiments are separate.",
        f"- Separate India Google AI Overview sample · {len(refs)} references from {sum(bool(r['links']) for r in sample['rows'])}/{len(sample['rows'])} searches. {pending} unresolved.",
        f"- Identical brand sets on {same}/{n} matched model-question pairs ({same/n:.1%}). Both sets were empty for {n-positive} pairs.",
        f"- Positive overlap (micro Jaccard) was {shared}/{union} ({shared/union:.1%}). This excludes shared absences.",
        "", "## Brand visibility", "",
        "Each answer counts at most once per brand. Multiple brands may appear together. Changes are percentage points.",
        "", f"| Brand | {old} | {new} | Change | Gained | Lost |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for brand in BRANDS:
        x = sum(brand in a for a,b in matched)
        y = sum(brand in b for a,b in matched)
        gained = sum(brand in b-a for a,b in matched)
        lost = sum(brand in a-b for a,b in matched)
        lines.append(f"| {brand} | {x}/{n} ({x/n:.0%}) | {y}/{n} ({y/n:.0%}) | {(y-x)*100/n:+.1f} | {gained} | {lost} |")
    tp = fp = fn = 0
    errors = []
    for text, truth in CASES:
        found = set(detect_brands(text))
        tp += len(found & truth)
        fp += len(found - truth)
        fn += len(truth - found)
        if found != truth:
            errors.append(f"- “{text}” — expected {', '.join(sorted(truth)) or 'none'}, detected {', '.join(sorted(found)) or 'none'}.")
    lines += ["", "## Brand detection stress test", "",
              f"Across {len(CASES)} hand-labelled synthetic examples, {tp} true positives, {fp} false positives and {fn} false negatives.",
              f"Micro precision {tp/(tp+fp):.1%}, recall {tp/(tp+fn):.1%}, F1 {2*tp/(2*tp+fp+fn):.1%}.",
              "These are development examples used to tune the detector. They target aliases and ambiguous names. They cannot establish accuracy on real answers.",
              "", *errors, "", "## Question and draft evidence", "",
              f"- {audit['recurring']}/{audit['groups']} exported groups had multiple mentions. The rest are single observations.",
              f"- {audit['dated']} groups had dates. {audit['sources']} unique example links came from " +
              ", ".join(f"{domain} ({count})" for domain,count in sorted(audit['domains'].items())) + ".",
              f"- {audit['drafts']}/3 drafts linked to a matching source thread and passed the limited phrase screen.",
              "", "## Interpretation", "",
              "Two dates give a repeatability check only. A zero measures the sampled answers and cannot establish market-wide absence. "
              "Editorial usefulness, semantic grouping quality, and factual accuracy require human review. "
              "A sleeping Render instance can miss a scheduled job. These offline checks do not verify unattended execution."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    report = evaluate()
    Path("EVALUATION.md").write_text(report, encoding="utf8")
    print(report.encode("ascii", "replace").decode())
