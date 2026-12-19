"""Signal collectors. Each module exposes fetch() -> list[RawSignal]."""

from app.collectors.base import RawSignal, looks_like_question, normalize_text, to_utc

__all__ = ["RawSignal", "looks_like_question", "normalize_text", "to_utc"]
