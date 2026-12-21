"""Brand mention detection for share-of-voice measurement.

Word-boundary matching on each brand's aliases. Short generic aliases (e.g. "plum")
are deliberately not bare words that appear inside longer tokens.
"""

from __future__ import annotations

import re

from app.constants import BRANDS

_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    brand: [
        re.compile(rf"(?<![A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9])", re.IGNORECASE)
        for alias in aliases
    ]
    for brand, aliases in BRANDS.items()
}


_COMMON = {
    "Pilgrim": re.compile(r"\bpilgrims?\s+(?:visiting|on|at|journey|route|trail|shrine|travelling)\b", re.I),
    "Minimalist": re.compile(r"\bminimalist\s+(?:hair\s*care\s+|skin\s*care\s+)?(?:routine|approach|lifestyle|design|style|regimen)\b", re.I),
    "Plum": re.compile(r"\bplum\s+(?:seed\s+|kernel\s+)?(?:oil|fruit|extract|colour|color|shade|juice)\b", re.I),
}


def _matches(brand, patterns, text):
    if brand in _COMMON:
        text = _COMMON[brand].sub(" ", text)
    if brand == "WOW Skin Science":
        text = re.sub(r"\bwow['’]s(?!\s+(?:onion|shampoo|hair|serum|oil|conditioner|rosemary|anti|skin))", " ", text, flags=re.I)
    return any(pattern.search(text) for pattern in patterns)


def detect_brands(text: str) -> list[str]:
    """Return the brands mentioned in text, in a stable (declaration) order."""
    if not text:
        return []
    return [
        brand
        for brand, patterns in _PATTERNS.items()
        if _matches(brand, patterns, text)
    ]


def brand_citations(citations: list[str]) -> dict[str, int]:
    """Count how many citations point at each brand's own domain."""
    counts = {brand: 0 for brand in BRANDS}
    for url in citations or []:
        for brand in detect_brands(url):
            counts[brand] += 1
    return counts
