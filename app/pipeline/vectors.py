"""Vectorisation for question clustering.

Primary path: OpenAI embeddings (dense). Fallback: TF-IDF lexical vectors, so the
pipeline still works when no API key is configured (e.g. offline demo/tests).
"""

from __future__ import annotations

import logging
import math
import re
from collections import Counter

from app.config import get_settings

logger = logging.getLogger(__name__)

_WORD = re.compile(r"[a-z][a-z']+")

STOPWORDS: set[str] = {
    "the", "a", "an", "and", "or", "for", "to", "of", "in", "on", "is", "are",
    "was", "were", "be", "been", "being", "it", "its", "this", "that", "these",
    "those", "with", "my", "i", "me", "you", "your", "we", "our", "us", "they",
    "them", "their", "do", "does", "did", "but", "not", "so", "if", "as", "at",
    "by", "from", "have", "has", "had", "can", "could", "should", "would",
    "will", "what", "which", "how", "why", "when", "who", "whom", "any", "all",
    "some", "need", "help", "recommend", "really", "actually", "just", "also",
    "after", "before", "get", "got", "make", "made", "use", "used", "using",
    "there", "here", "about", "into", "than", "then", "too", "very", "much",
    "more", "most", "out", "up", "down", "over", "am", "been", "been",
}


def tokenize(text: str) -> list[str]:
    return [w for w in _WORD.findall((text or "").lower()) if w not in STOPWORDS and len(w) > 2]


def top_keywords(texts: list[str], k: int = 5) -> list[str]:
    """Most frequent content words across a cluster, frequency-then-length ordered."""
    counter: Counter[str] = Counter()
    for text in texts:
        counter.update(set(tokenize(text)))
    ranked = sorted(counter.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))
    return [word for word, _ in ranked[:k]]


def normalize_dense(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / norm for x in vector]


def dot(a, b) -> float:
    """Cosine similarity for a pair of already-normalised vectors.

    Handles both dense (list) and sparse (dict) representations.
    """
    if isinstance(a, dict) and isinstance(b, dict):
        if len(a) > len(b):
            a, b = b, a
        return sum(value * b.get(key, 0.0) for key, value in a.items())
    return sum(x * y for x, y in zip(a, b))


def lexical_vectors(texts: list[str]) -> list[dict[str, float]]:
    docs = [Counter(tokenize(text)) for text in texts]
    total = len(texts) or 1
    doc_freq: Counter[str] = Counter()
    for doc in docs:
        doc_freq.update(doc.keys())

    vectors: list[dict[str, float]] = []
    for doc in docs:
        weighted = {
            word: tf * (math.log((1 + total) / (1 + doc_freq[word])) + 1.0)
            for word, tf in doc.items()
        }
        norm = math.sqrt(sum(v * v for v in weighted.values())) or 1.0
        vectors.append({word: v / norm for word, v in weighted.items()})
    return vectors


def _embed_dense(texts: list[str]) -> list[list[float]] | None:
    settings = get_settings()
    if not settings.has_openai:
        return None
    try:
        from openai import OpenAI

        client = OpenAI(api_key=settings.openai_api_key)
        response = client.embeddings.create(model=settings.embedding_model, input=texts)
        return [normalize_dense(item.embedding) for item in response.data]
    except Exception as exc:  # noqa: BLE001 - fall back to lexical vectors
        logger.warning("embedding failed, using lexical fallback: %s", exc)
        return None


def build_vectors(texts: list[str]) -> tuple[list, str]:
    """Return (vectors, kind) where kind is 'dense' (embeddings) or 'sparse' (lexical)."""
    dense = _embed_dense(texts)
    if dense is not None:
        return dense, "dense"
    return lexical_vectors(texts), "sparse"
