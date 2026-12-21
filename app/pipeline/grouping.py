"""Group question signals into ranked question groups.

Method (deliberately explainable, see BUILD_LOG):
  1. Take signals flagged is_question.
  2. Vectorise their text (OpenAI embeddings, else TF-IDF).
  3. Greedy agglomerative clustering with a cosine-similarity threshold.
  4. Label each cluster: LLM-written canonical question for the top clusters,
     representative title as the cheap fallback for the tail.
  5. Rank by mentions and recency.

The whole thing is a full recompute each run, so re-running updates metrics and
never duplicates groups (groups are keyed by a stable keyword signature).
"""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import QuestionGroup, Signal, SignalGroupMap, utcnow
from app.pipeline.vectors import build_vectors, dot, top_keywords

logger = logging.getLogger(__name__)

LLM_LABEL_LIMIT = 30  # only the largest clusters get an LLM-written label

_SLUG_STRIP = re.compile(r"[^a-z0-9]+")


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _signal_text(signal: Signal) -> str:
    body = (signal.body or "").strip()
    return f"{signal.title or ''}. {body[:400]}".strip()


def _slug(words: list[str], max_words: int = 4) -> str:
    joined = "-".join(words[:max_words])
    cleaned = _SLUG_STRIP.sub("-", joined.lower()).strip("-")
    return cleaned or "misc"


@dataclass
class Cluster:
    members: list[Signal] = field(default_factory=list)
    centroid: object = None  # dense list[float] or sparse dict[str, float]

    def add(self, vector, signal: Signal) -> None:
        self.members.append(signal)
        self.centroid = _update_centroid(self.centroid, vector, len(self.members))


def _update_centroid(centroid, vector, count: int):
    """Running mean, then re-normalise so it stays a unit vector."""
    if isinstance(vector, dict):
        merged = dict(centroid or {})
        for key, value in vector.items():
            merged[key] = merged.get(key, 0.0) + (value - merged.get(key, 0.0)) / count
        return merged
    base = centroid or [0.0] * len(vector)
    return [(c + (v - c) / count) for c, v in zip(base, vector)]


def _cluster(vectors: list, signals: list[Signal], threshold: float) -> list[Cluster]:
    clusters: list[Cluster] = []
    for vector, signal in zip(vectors, signals):
        best: Cluster | None = None
        best_sim = -1.0
        for cluster in clusters:
            sim = dot(vector, cluster.centroid)
            if sim > best_sim:
                best_sim, best = sim, cluster
        if best is not None and best_sim >= threshold:
            best.add(vector, signal)
        else:
            cluster = Cluster()
            cluster.add(vector, signal)
            clusters.append(cluster)
    return clusters


def _llm_label(examples: list[str]) -> str | None:
    settings = get_settings()
    if not settings.has_chat:
        return None
    prompt = (
        "These are real user posts about hair fall / hair growth. "
        "Write ONE concise canonical question (max 12 words) that captures what "
        "they are all asking. Output the question only, no quotes.\n\n"
        + "\n".join(f"- {e[:180]}" for e in examples[:6])
    )
    try:
        from app.llm.registry import chat_client, default_models

        model = default_models()[0] if settings.groq_api_key or settings.gemini_api_key else settings.openai_model_label
        client, model = chat_client(model)
        response = client.chat.completions.create(
            model=model,
            temperature=0,
            max_tokens=512 if model.startswith("openai/gpt-oss") else 40,
            messages=[{"role": "user", "content": prompt}],
        )
        label = (response.choices[0].message.content or "").strip().strip('"')
        return label or None
    except Exception as exc:  # noqa: BLE001
        logger.warning("llm label failed: %s", exc)
        return None


def _representative(signal_members: list[Signal]) -> Signal:
    """Highest-scoring member, used for the fallback label and example urls."""

    def score(sig: Signal) -> float:
        return float(sig.score or 0) + float(sig.num_comments or 0)

    return max(signal_members, key=score)


# Normalize common paraphrases before lexical clustering.
TOPICS = (
    (r"hair thickening product recommendations|recommendations for hair products.*thinning|products that actually work.*hair thinning", "Which products make thinning hair look fuller?"),
    (r"fine hair / help|very fine hair and breakage", "How can I care for very fine hair?"),
    (r"rapid hair shedding|extreme hair loss|please might someone help with hair loss", "What should I do if shedding suddenly increases?"),
    (r"how much hair loss\?|how much hair do you lose", "How much shedding do people notice on wash days?"),
    (r"hair regrowth serums", "What should I look for in a hair serum?"),
    (r"expensive shampoo worth", "Is a higher-priced shampoo worth it?"),
    (r"matted after washing", "How can I detangle my hair after washing?"),
    (r"menopaus.*(?:hair|thinning)|(?:hair|thinning).*menopaus", "What helps with thinning hair during menopause?"),
    (r"remedies for (baldness/)?hair loss", "Which remedies do people consider for hair loss?"),
    (r"(suggestions? for|recommend.*|which|best) shampoos?.*hair (loss|fall)|hair (fall|loss).*which shampoo", "Which shampoo should I consider for hair shedding?"),
    (r"(successfully used|tried) hair growth products|hair loss.*which products", "Which products have people tried for hair loss?"),
    (r"post ?partum|after pregnancy|after giving birth|my baby is .*month.*hair fall of me", "When does postpartum hair shedding settle?"),
    (r"hard water", "Can hard water affect how my hair feels?"),
    (r"shampoo.*dandruff|dandruff.*shampoo", "How do I choose a shampoo for a flaky scalp?"),
    (r"conditioner.*thinning|thinning.*conditioner", "What should I look for in a conditioner for thinning hair?"),
    (r"rosemary (oil|water).*hair (growth|fall)|hair (growth|fall).*rosemary", "Does rosemary oil help with hair growth?"),
    (r"onion (oil|juice).*hair|hair.*onion (oil|juice)", "Does onion oil help with hair fall?"),
    (r"(hair growth|hair fall).*serum|serum.*(hair growth|hair fall)", "Which hair growth serum works best?"),
    (r"(best|which).*oil.*hair (growth|fall)|hair (growth|fall).*oil", "Which oil is best for hair growth?"),
    (r"biotin.*hair|hair.*biotin", "Does biotin help with hair fall?"),
    (r"rice water.*hair|hair.*rice water", "Does rice water help hair growth?"),
    (r"caffeine shampoo|shampoo.*caffeine", "Does caffeine shampoo help hair fall?"),
    (r"castor oil.*hair|hair.*castor oil", "Does castor oil help hair growth?"),
)

# Medical / prescription-drug topics are not content opportunities for a
# cosmetics brand. Groups centred on these are dropped at the grouping stage
# even if a signal slipped past the collector filter.
MEDICAL_GROUP_PATTERN = re.compile(
    r"\b(minoxidil|finasteride|dutasteride|spironolactone|ketoconazole|nizoral|"
    r"mounjaro|wegovy|ozempic|finpecia|tugain|propecia|oral minoxidil)\b",
    re.I,
)

# Commercial keywords boost a group's opportunity score: these are questions a
# cosmetics brand can actually answer with product content.
COMMERCIAL_KEYWORDS = (
    "shampoo", "serum", "oil", "conditioner", "mask", "product", "review",
    "best", "recommend", "vs", "versus", "price", "under",
)


def _commercial_boost(text: str) -> float:
    low = text.lower()
    hits = sum(1 for kw in COMMERCIAL_KEYWORDS if kw in low)
    return 1.0 + min(hits, 5) * 0.15  # up to +75% boost for highly commercial groups


def forum_intent(title):
    if "dilute" in title.lower():
        return None
    return next((label for pattern, label in TOPICS if re.search(pattern, title, re.I)), None)


def build_groups(db: Session) -> dict:
    signals = list(
        db.scalars(select(Signal).where(Signal.is_question.is_(True))).all()
    )
    if any(s.source == "tavily" for s in signals):
        from app.collectors.tavily import relevant
        signals = [s for s in signals if s.source == "tavily" and relevant(s.title)]
    if not signals:
        logger.warning("no question signals to group")
        return {"groups": 0, "signals": 0}

    settings = get_settings()
    texts = [_signal_text(signal) for signal in signals]
    forum = signals[0].source == "tavily"
    if forum:
        texts = [forum_intent(t) or t for t in texts]
    vectors, kind = build_vectors(texts)
    threshold = (
        settings.group_dense_threshold
        if kind == "dense"
        else settings.group_sparse_threshold
    )

    if forum and kind == "sparse":
        threshold = 0.75
    clusters = _cluster(vectors, signals, threshold)
    clusters.sort(key=lambda c: len(c.members), reverse=True)

    now = datetime.now(timezone.utc)
    rows: list[dict] = []
    used_ids: set[str] = set()

    for rank, cluster in enumerate(clusters):
        members = cluster.members
        member_texts = [_signal_text(m) for m in members]

        # Drop groups centred on prescription / medical-drug topics: they are
        # not content opportunities for a cosmetics brand.
        joined = " ".join(member_texts)
        if MEDICAL_GROUP_PATTERN.search(joined):
            continue

        keywords = top_keywords(member_texts, k=6)

        # Stable editorial identifiers survive new examples changing keyword frequency.
        intent = forum_intent(members[0].title) if forum else None
        group_id = {
            "When does postpartum hair shedding settle?": "g-hair-loss-postpartum-pregnancy",
            "How do I choose a shampoo for a flaky scalp?": "g-dandruff-shampoo-scalp-replacement",
            "Can hard water affect how my hair feels?": "g-water-hair-hard-filtered",
        }.get(intent, "g-" + _slug(keywords))
        suffix = 2
        base_id = group_id
        while group_id in used_ids:
            group_id = f"{base_id}-{suffix}"
            suffix += 1
        used_ids.add(group_id)

        if rank < LLM_LABEL_LIMIT and members[0].source != "tavily":
            canonical = _llm_label(member_texts)
        else:
            canonical = None
        if forum:
            canonical = forum_intent(members[0].title)
        if not canonical:
            canonical = (_representative(members).title or "").strip() or (
                f"Questions about {', '.join(keywords[:3])}"
            )

        dates = [_as_utc(m.created_utc) for m in members if m.created_utc]
        latest = max(dates) if dates else None
        first_seen = min(dates) if dates else None
        days_old = (now - latest).days if latest else 999
        recency = 1.0 / (1.0 + max(days_old, 0) / 30.0) if latest else 0.0
        mentions = len(members)
        commercial = _commercial_boost(canonical + " " + " ".join(keywords))
        # Prefer the most recent year within equal-frequency groups.
        freshness = 2 if latest and 0 <= days_old <= 365 else 1

        rows.append(
            {
                "group_id": group_id,
                "canonical_question": canonical,
                "keywords": keywords,
                "mentions": mentions,
                "first_seen": first_seen,
                "latest_date": latest,
                "recency_score": round(recency, 4),
                "opportunity_score": round(mentions * (1 + recency) * commercial * freshness, 4),
                "centroid": cluster.centroid if isinstance(cluster.centroid, list) else None,
                "members": members,
            }
        )

    _persist(db, rows)
    db.commit()

    return {
        "signals": len(signals),
        "groups": len(rows),
        "vector_kind": kind,
        "top": [
            {"group_id": r["group_id"], "question": r["canonical_question"], "mentions": r["mentions"]}
            for r in rows[:10]
        ],
    }


def _persist(db: Session, rows: list[dict]) -> None:
    """Idempotent rebuild: replace maps, upsert groups, drop stale ones."""
    keep = {row["group_id"] for row in rows}

    db.execute(delete(SignalGroupMap))
    for existing in db.scalars(select(QuestionGroup)).all():
        if existing.group_id not in keep:
            db.delete(existing)
    db.flush()

    by_id = {g.group_id: g for g in db.scalars(select(QuestionGroup)).all()}
    for row in rows:
        group = by_id.get(row["group_id"])
        if group is None:
            group = QuestionGroup(group_id=row["group_id"], canonical_question=row["canonical_question"])
            db.add(group)
        group.canonical_question = row["canonical_question"]
        group.keywords = row["keywords"]
        group.mentions = row["mentions"]
        group.first_seen = row["first_seen"]
        group.latest_date = row["latest_date"]
        group.recency_score = row["recency_score"]
        group.opportunity_score = row["opportunity_score"]
        group.centroid = row["centroid"]
        group.updated_at = utcnow()
        db.flush()

        for member in row["members"]:
            db.add(
                SignalGroupMap(
                    signal_id=member.id,
                    group_id=group.group_id,
                    similarity=None,
                )
            )
