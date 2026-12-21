"""Central configuration: sources, queries, brands and the fixed SoV question pool."""

from __future__ import annotations

# Subreddits to search (brief names these first three; the rest add volume).
SUBREDDITS: list[str] = [
    "IndianSkincareAddicts",
    "HaircareScience",
    "IndianBeautyDeals",
    "Hair",
    "IndianHaircare",
]

# Search phrases per subreddit (kept small to stay inside free rate limits).
QUERIES: list[str] = [
    "hair fall",
    "hairfall",
    "hair growth",
    "hair loss",
    "rosemary oil hair",
    "onion oil hair",
    "biotin hair",
    "best shampoo hair fall",
    "hair thinning",
    "minoxidil",
]

# Brand -> surface forms used to detect mentions in AI answers.
# Order matters: Pilgrim is the brand we own.
BRANDS: dict[str, list[str]] = {
    "Pilgrim": ["pilgrim", "discoverpilgrim"],
    "Minimalist": ["minimalist", "be minimalist", "beminimalist"],
    "Mamaearth": ["mamaearth", "mama earth"],
    "The Derma Co": ["the derma co", "dermaco", "derma co", "thedermaco", "derma-co", "derma‑co"],
    "Plum": ["plum", "plum goodness"],
    "WOW Skin Science": ["wow skin science", "wowskinscience", "wow hair", "wow's", "wow’s", "buywow"],
}

COMPETITORS: list[str] = [b for b in BRANDS if b != "Pilgrim"]

# Fixed pool of buyer questions measured on every share-of-voice run.
# Versioned deliberately: keep this list stable so results stay comparable over time.
POOL_QUESTIONS: list[dict[str, str]] = [
    {"question": "What is the best shampoo for hair fall in India?", "category": "hair fall", "intent": "commercial"},
    {"question": "Which shampoo is best for hair fall and hair growth?", "category": "hair fall", "intent": "commercial"},
    {"question": "Does rosemary oil really help with hair growth?", "category": "hair growth", "intent": "informational"},
    {"question": "What causes hair fall in Indian women?", "category": "hair fall", "intent": "informational"},
    {"question": "Is onion oil effective for hair fall?", "category": "hair fall", "intent": "informational"},
    {"question": "Which serum is best for hair growth?", "category": "hair growth", "intent": "commercial"},
    {"question": "Does biotin help with hair fall?", "category": "hair fall", "intent": "informational"},
    {"question": "What is the best treatment for hair thinning?", "category": "hair growth", "intent": "commercial"},
    {"question": "How can I reduce hair fall naturally at home?", "category": "hair fall", "intent": "informational"},
    {"question": "Is minoxidil safe for long-term use?", "category": "hair growth", "intent": "informational"},
    {"question": "What is the best anti-dandruff shampoo for hair fall?", "category": "hair fall", "intent": "commercial"},
    {"question": "Does hard water cause hair fall?", "category": "hair fall", "intent": "informational"},
    {"question": "What should I do for postpartum hair fall?", "category": "hair fall", "intent": "informational"},
    {"question": "Which oil is best for hair growth?", "category": "hair growth", "intent": "commercial"},
    {"question": "Is hair fall after weight loss normal?", "category": "hair fall", "intent": "informational"},
    {"question": "How do I stop hair fall after shampooing?", "category": "hair fall", "intent": "informational"},
    {"question": "What is the best hair mask for hair growth?", "category": "hair growth", "intent": "commercial"},
    {"question": "Are hair growth serums actually effective?", "category": "hair growth", "intent": "informational"},
    {"question": "Which vitamins help reduce hair fall?", "category": "hair fall", "intent": "informational"},
    {"question": "How can I regrow hair on the crown?", "category": "hair growth", "intent": "informational"},
    {"question": "Is rice water good for hair growth?", "category": "hair growth", "intent": "informational"},
    {"question": "How often should I wash my hair if I have hair fall?", "category": "hair fall", "intent": "informational"},
    {"question": "Which is better for hair fall: oiling or serum?", "category": "hair fall", "intent": "comparison"},
    {"question": "Does derma rolling help hair growth?", "category": "hair growth", "intent": "informational"},
    {"question": "What is the best shampoo for hair fall and dandruff?", "category": "hair fall", "intent": "commercial"},
]
