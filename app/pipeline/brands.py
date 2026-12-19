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


def detect_brands(text: str) -> list[str]:
    """Return the brands mentioned in text, in a stable (declaration) order."""
    if not text:
        return []
    return [
        brand
        for brand, patterns in _PATTERNS.items()
        if any(pattern.search(text) for pattern in patterns)
    ]


def brand_citations(citations: list[str]) -> dict[str, int]:
    """Count how many citations point at each brand's own domain."""
    counts = {brand: 0 for brand in BRANDS}
    for url in citations or []:
        for brand in detect_brands(url):
            counts[brand] += 1
    return counts
