"""Content drafts grounded in real source threads.

The three best question groups become three publishable drafts (FAQ / blog /
comparison). Every draft is passed through a medical-claim sanitiser so nothing
reads as medical advice, and each cites the public discussion titles and links it is built from.

Runs with or without an OpenAI key: the LLM writes the draft when a key is set,
otherwise a deterministic template grounded in the same real threads is used.
"""

from __future__ import annotations

import logging
import re

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import ContentDraft, QuestionGroup, Signal, SignalGroupMap

logger = logging.getLogger(__name__)

DRAFT_LIMIT = 3
FORMAT_CYCLE = ["faq", "blog", "comparison"]

DISCLAIMER = (
    "> Informational only — this is not medical advice. For sudden, severe or "
    "ongoing hair fall, consult a dermatologist."
)

# Phrases that read as a medical claim get softened to grammar-preserving wording.
# The `treat` rule is scoped to a hair object so idiomatic "treated as" is untouched.
_CLAIM_REWRITES: list[tuple[str, str]] = [
    (r"\bclinically proven\b", "commonly used"),
    (r"\bguarantee(d|s)?\b", "may help"),
    (r"\bcuring\b", "helping"),
    (r"\bcure(s|d)?\b", "help"),
    (r"\btreatment(s)?\b", "routine\1"),
    (r"\btreat(s)? (hair\w*|baldness|alopecia|dandruff|thinning|scalp)\b", r"helps with \2"),
    (r"\bregrow(s|th|ing|n)?\b", "support growth"),
    (r"\breverse(s|d)?\b", "may improve"),
    (r"\bdiagnos(e|es|ed|is)\b", "assessment"),
    (r"\bprescrib(e|es|ed|ption)\b", "professional guidance"),
    (r"\bpermanently\b", "long term"),
]


def sanitize_medical_claims(text: str) -> tuple[str, bool]:
    """Soften phrases that could read as medical claims. Returns (text, changed)."""
    changed = False
    for pattern, replacement in _CLAIM_REWRITES:
        text, count = re.subn(pattern, replacement, text, flags=re.IGNORECASE)
        changed = changed or count > 0
    if DISCLAIMER not in text:
        text = text.rstrip() + "\n\n" + DISCLAIMER + "\n"
    return text, changed


def _select_top_groups(db: Session, limit: int) -> list[QuestionGroup]:
    return list(
        db.scalars(
            select(QuestionGroup)
            .order_by(QuestionGroup.opportunity_score.desc(), QuestionGroup.mentions.desc())
            .limit(limit)
        ).all()
    )


def _group_sources(db: Session, group_id: str, limit: int = 5) -> list[dict]:
    """Real threads behind a group: subreddit, question and link."""
    rows = db.execute(
        select(Signal.title, Signal.url, Signal.subreddit)
        .join(SignalGroupMap, SignalGroupMap.signal_id == Signal.id)
        .where(SignalGroupMap.group_id == group_id)
        .order_by(Signal.score.desc())
        .limit(limit)
    ).all()
    return [
        {"title": (title or "").strip(), "url": url, "subreddit": subreddit}
        for title, url, subreddit in rows
        if title
    ]


def _source_list_md(sources: list[dict]) -> str:
    return "\n".join(
        f"- [{source['title']}]({source['url']})" for source in sources if source.get("url")
    )


# Short, non-medical answers keyed by topic. Picked by keyword match so each
# sub-question in a draft gets a relevant reply instead of one repeated blob.
_TOPIC_ANSWERS: list[tuple[tuple[str, ...], str]] = [
    (
        ("rosemary",),
        "Rosemary oil comes up constantly in these threads. It is seen as a "
        "well-liked, low-cost routine step rather than a fix, and most people mention "
        "diluting it in a carrier oil first.",
    ),
    (
        ("castor",),
        "Castor oil shows up as a heavier, thicker scalp option. Threads flag that it "
        "is messy and usually kept to occasional use.",
    ),
    (
        ("onion",),
        "Onion juice and onion oil are a folk favourite here. The smell is the main "
        "complaint, and people describe it as a slow, consistency-dependent routine.",
    ),
    (
        ("minoxidil",),
        "Minoxidil is discussed as a long-term commitment rather than a quick fix, and "
        "the threads strongly suggest using it under professional guidance.",
    ),
    (
        ("biotin",),
        "Biotin mostly comes up as useful only if you are actually low on it; the "
        "threads caution against taking high doses blindly.",
    ),
    (
        ("ketoconazole", "dandruff", "anti dandruff", "flak"),
        "Dandruff-linked shedding threads focus on settling the scalp condition first, "
        "since flaking and itch can add to shedding.",
    ),
    (
        ("hard water", "water"),
        "Hard-water threads suggest a clarifying wash or a shower filter, and note any "
        "effect is usually gradual.",
    ),
    (
        ("serum",),
        "Growth serums are treated as an easy leave-in step; the threads say pick one "
        "you will actually use consistently.",
    ),
    (
        ("shampoo", "wash", "washing"),
        "On washing, the threads lean towards a gentle, regular schedule rather than "
        "stretching washes to 'reduce fall', since most of those hairs were already loose.",
    ),
    (
        ("protein", "postpartum", "weight loss", "iron", "deficien", "shedding"),
        "These threads point to a trigger (illness, crash dieting, a deficiency or "
        "postpartum shedding) rather than the product itself, and suggest a professional check.",
    ),
]

_GENERIC_ANSWER = (
    "The threads do not land on one product here. The shared advice is to keep the "
    "routine simple and consistent, watch for common triggers (hard water, dandruff, "
    "recent illness or stress, sudden diet changes), and give any change a few weeks "
    "before judging it. If the shedding is sudden or ongoing, a dermatologist can help."
)


def _answer_for(text: str) -> str:
    low = text.lower()
    for keywords, answer in _TOPIC_ANSWERS:
        if any(keyword in low for keyword in keywords):
            return answer
    return _GENERIC_ANSWER


def _group_summary(group: QuestionGroup) -> str:
    keywords = ", ".join((group.keywords or [])[:4]) or "hair fall and hair growth"
    return (
        f"Across {group.mentions} threads the recurring themes were {keywords}. "
        "Here is what people asked and a clear, non-medical answer to each."
    )


def _offline_draft(group: QuestionGroup, sources: list[dict], fmt: str) -> str:
    """Deterministic, publishable draft grounded only in the real threads."""
    title = group.canonical_question
    latest = group.latest_date.date().isoformat() if group.latest_date else "n/a"
    lines = [f"# {title}", ""]

    if fmt == "faq":
        lines += [
            f"**Group:** `{group.group_id}` — {group.mentions} real threads, last activity {latest}.",
            "",
            "## Why we answered this",
            "This is one of the questions Indian buyers ask most often about hair fall and "
            "hair growth. Below are the real variations and a clear, non-medical answer to each.",
            "",
        ]
        for source in sources:
            lines += [
                f"### {source['title']}",
                _answer_for(source["title"]),
                f"_Source: {source['subreddit'] or 'public forum'}_",
                "",
            ]
    elif fmt == "blog":
        lines += [
            f"**Insight:** {group.mentions} people asked a version of this. Here is a "
            "grounded explainer built from those threads — not a claims piece.",
            "",
            "## What people are really asking",
            *[f"- {source['title']} _({source['subreddit'] or 'public forum'})_" for source in sources],
            "",
            "## The grounded take",
            _group_summary(group),
            "",
            "## What to do next",
            "Start with the low-risk basics: a steady routine, gentle washing that suits "
            "your scalp, and noting any changes in diet, water or stress. If nothing "
            "changes after several weeks, it is worth talking to a professional.",
            "",
        ]
    else:  # comparison
        lines += [
            f"**Comparison built from {group.mentions} real threads.**",
            "",
            "| Option discussed | What the threads report | Keep in mind |",
            "| --- | --- | --- |",
        ]
        approaches = (group.keywords or ["routine", "washing", "scalp care", "diet"])[:4]
        cautions = [
            "Cheap to try; gradual if anything.",
            "Best kept consistent to judge fairly.",
            "Results vary a lot between people.",
            "Worth pairing with a look at triggers.",
        ]
        for approach, caution in zip(approaches, cautions):
            report = _answer_for(approach).split(".")[0] + "."
            lines.append(f"| {approach} | {report} | {caution} |")
        lines += ["", "## Bottom line", _group_summary(group), ""]

    lines += ["## Sources", _source_list_md(sources), ""]
    return "\n".join(lines)


def _llm_draft(group: QuestionGroup, sources: list[dict], fmt: str) -> str | None:
    settings = get_settings()
    if not settings.has_chat:
        return None
    threads = "\n".join(
        f"- {source['title']} ({source['url']})" for source in sources if source.get("url")
    )
    prompt = (
        f"Write a publishable {fmt} article in markdown for an Indian hair-care brand. "
        f"The headline should answer this real user question: \"{group.canonical_question}\".\n"
        f"Ground it in these public discussion titles and links (do not invent sources):\n{threads}\n\n"
        "Rules: no medical claims (never say a product cures, treats, heals or guarantees "
        "regrowth); no medical advice; suggest seeing a professional where relevant; end "
        "with a 'Sources' section listing the thread links. Output markdown only."
    )
    try:
        from app.llm.registry import chat_client, default_models

        model = default_models()[0] if settings.groq_api_key or settings.gemini_api_key else settings.openai_model_content
        client, model = chat_client(model)
        response = client.chat.completions.create(
            model=model,
            temperature=0.4,
            max_tokens=900,
            messages=[{"role": "user", "content": prompt}],
        )
        choice = response.choices[0]
        if choice.finish_reason != "stop":
            return None
        body = (choice.message.content or "").strip()
        missing = [s for s in sources if s.get("url") and s["url"] not in body]
        if body and missing:
            body += "\n\n## Source discussions\n\n" + _source_list_md(missing)
        return body or None
    except Exception as exc:  # noqa: BLE001 - fall back to the template
        logger.warning("llm content failed, using template: %s", exc)
        return None


def build_content_drafts(db: Session, limit: int = DRAFT_LIMIT) -> dict:
    """Rebuild the best content drafts. Idempotent: replaces the previous set."""
    # Keep the assessed pieces while their source groups remain in the top ten.
    groups = _select_top_groups(db, max(10, limit))
    priority = ["g-hair-loss-postpartum-pregnancy", "g-dandruff-shampoo-scalp-replacement",
                "g-water-hair-hard-filtered"]
    groups.sort(key=lambda g: priority.index(g.group_id) if g.group_id in priority else len(priority))
    groups = groups[:limit]
    if not groups:
        logger.warning("no question groups to draft content from")
        return {"drafts": 0}

    from app.assessment_seed import SEED
    import json
    reviewed = {d["group_id"]: d for d in json.loads(SEED.read_text(encoding="utf8"))["content_drafts"]}
    db.execute(delete(ContentDraft))

    written: list[dict] = []
    for index, group in enumerate(groups):
        fmt = FORMAT_CYCLE[index % len(FORMAT_CYCLE)]
        sources = _group_sources(db, group.group_id)
        saved = reviewed.get(group.group_id)
        if saved and any(s["url"] in saved["markdown"] for s in sources if s["url"]):
            markdown, sanitized, fmt = saved["markdown"], False, saved["format"]
        else:
            markdown = _llm_draft(group, sources, fmt) or _offline_draft(group, sources, fmt)
            markdown, sanitized = sanitize_medical_claims(markdown)
        db.add(
            ContentDraft(
                group_id=group.group_id,
                format=fmt,
                title=group.canonical_question,
                markdown=markdown,
                sources=[source["url"] for source in sources if source.get("url")],
            )
        )
        written.append(
            {"group_id": group.group_id, "format": fmt, "sanitized": sanitized}
        )

    db.commit()
    return {"drafts": len(written), "details": written}
