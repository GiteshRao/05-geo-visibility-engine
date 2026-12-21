"""LLM provider registry: model adapters for share-of-voice measurement.

The prompt never names any brand, so measurement is not biased toward Pilgrim.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field

from app.config import get_settings

logger = logging.getLogger(__name__)

PROMPT_TEMPLATE = (
    "You are answering a shopper's question about hair care in India. "
    "Answer helpfully in under 150 words. Recommend specific products or brands "
    "where relevant. Do not give medical advice.\n\nQuestion: {question}"
)

_URL = re.compile(r"https?://[^\s)\]\">]+")


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


@dataclass
class AnswerResult:
    text: str
    citations: list[str] = field(default_factory=list)


class BaseAdapter:
    name: str = "base"

    def answer(self, question: str) -> AnswerResult:  # pragma: no cover - interface
        raise NotImplementedError


class OpenAIAdapter(BaseAdapter):
    """Live adapter. Uses the Responses API + web search for real citations when
    enabled, otherwise plain chat completions."""

    def __init__(self, model: str) -> None:
        self.name = model

    def answer(self, question: str) -> AnswerResult:
        from openai import OpenAI

        settings = get_settings()
        client = OpenAI(api_key=settings.openai_api_key)
        prompt = PROMPT_TEMPLATE.format(question=question)

        if settings.openai_enable_web_search:
            try:
                return self._responses(client, prompt)
            except Exception as exc:  # noqa: BLE001 - degrade to chat completions
                logger.warning("responses API failed, using chat completions: %s", exc)
        return self._chat(client, prompt)

    def _responses(self, client, prompt: str) -> AnswerResult:
        response = client.responses.create(
            model=self.name,
            input=prompt,
            tools=[{"type": "web_search_preview"}],
        )
        text = getattr(response, "output_text", "") or ""
        citations: list[str] = []
        for item in getattr(response, "output", []) or []:
            for content in getattr(item, "content", []) or []:
                for annotation in getattr(content, "annotations", []) or []:
                    url = getattr(annotation, "url", None)
                    if url:
                        citations.append(url)
        citations.extend(_URL.findall(text))
        return AnswerResult(text=text, citations=_dedupe(citations))

    def _chat(self, client, prompt: str) -> AnswerResult:
        response = client.chat.completions.create(
            model=self.name,
            temperature=0,
            messages=[{"role": "user", "content": prompt}],
        )
        text = response.choices[0].message.content or ""
        return AnswerResult(text=text, citations=_dedupe(_URL.findall(text)))


class OfflineStubAdapter(BaseAdapter):
    """Deterministic stand-in for offline runs / tests when no API key is set.

    Clearly labelled so its rows can never be mistaken for real model output.
    """

    def __init__(self, model: str = "offline-stub") -> None:
        self.name = model

    def answer(self, question: str) -> AnswerResult:
        digest = hashlib.sha256(question.encode()).hexdigest()
        pool = ["Pilgrim", "Minimalist", "Mamaearth", "The Derma Co", "Plum", "WOW Skin Science"]
        picks: list[str] = []
        for index in range(len(pool)):
            candidate = pool[int(digest[index], 16) % len(pool)]
            if candidate not in picks:
                picks.append(candidate)
            if len(picks) == 3:
                break
        text = (
            f"[offline-stub] Answer for: {question}. Commonly discussed options include "
            f"{', '.join(picks)}. Configure a provider key for real measurement."
        )
        return AnswerResult(text=text, citations=[f"https://offline.invalid/{digest[:8]}"])


def chat_client(model: str):
    from openai import OpenAI

    settings = get_settings()
    if model.startswith("openrouter:"):
        url = "https://openrouter.ai/api/v1"
        key = settings.openrouter_api_key
    elif model.startswith("gemini:"):
        url = "https://generativelanguage.googleapis.com/v1beta/openai/"
        key = settings.gemini_api_key
    elif model.startswith("groq:"):
        url = "https://api.groq.com/openai/v1"
        key = settings.groq_api_key
    else:
        return OpenAI(api_key=settings.openai_api_key), model
    if not key:
        raise ValueError("Missing provider key")
    return OpenAI(api_key=key, base_url=url, timeout=30, max_retries=2), model.split(":", 1)[1]


def answer_links(message, text):
    """Capture provider URL annotations even when the rendered text has no URL."""
    from app.pipeline.citations import domain
    urls = []
    for annotation in getattr(message, "annotations", None) or []:
        citation = (annotation.get("url_citation") if isinstance(annotation, dict)
                    else getattr(annotation, "url_citation", None))
        url = citation.get("url") if isinstance(citation, dict) else getattr(citation, "url", None)
        if domain(url):
            urls.append(url)
    return _dedupe(urls + _URL.findall(text))


class CompatibleAdapter(BaseAdapter):
    def __init__(self, model: str):
        self.name = model

    def answer(self, question: str) -> AnswerResult:
        client, model = chat_client(self.name)
        response = client.chat.completions.create(
            model=model, temperature=0,
            messages=[{"role": "user", "content": PROMPT_TEMPLATE.format(question=question)}],
        )
        text = (response.choices[0].message.content or "").strip()
        if not text:
            raise ValueError("Empty model answer")
        return AnswerResult(text, answer_links(response.choices[0].message, text))


def default_models() -> list[str]:
    settings = get_settings()
    models = []
    if settings.groq_api_key:
        models.append("groq:" + settings.groq_model)
    if settings.gemini_api_key:
        models.append("gemini:" + settings.gemini_model)
    if models:
        return models
    if not settings.has_openai:
        return ["offline-stub"]
    models = [settings.openai_model_sov]
    if (
        settings.openai_model_sov_secondary
        and settings.openai_model_sov_secondary != settings.openai_model_sov
    ):
        models.append(settings.openai_model_sov_secondary)
    return models


def get_adapter(model: str) -> BaseAdapter:
    if model == "offline-stub":
        return OfflineStubAdapter()
    if model.startswith(("groq:", "gemini:")):
        return CompatibleAdapter(model)
    return OpenAIAdapter(model)
