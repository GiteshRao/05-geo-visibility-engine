"""Typed application settings loaded from environment variables (.env locally)."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database
    database_url: str = "sqlite:///./geo.db"

    # OpenAI
    openai_api_key: str = ""
    openai_model_sov: str = "gpt-4o-mini"
    openai_model_sov_secondary: str = "gpt-4o"
    openai_model_label: str = "gpt-4o-mini"
    openai_model_content: str = "gpt-4o-mini"
    openai_enable_web_search: bool = True  # use Responses API + web search for citations
    embedding_model: str = "text-embedding-3-small"

    # Question-grouping thresholds: min cosine similarity to join a cluster.
    group_dense_threshold: float = 0.78  # OpenAI embeddings (dense)
    group_sparse_threshold: float = 0.28  # TF-IDF lexical fallback (sparse)

    # Reddit OAuth (reserved until the access request is approved)
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_user_agent: str = "geo-visibility-engine/0.1"

    # Sources
    enable_live_sources: bool = True
    pullpush_base_url: str = "https://api.pullpush.io"
    arctic_shift_base_url: str = "https://arctic-shift.photon-reddit.com"

    # Scheduling
    run_hour_utc: int = 2
    run_day_of_week: str = "mon"
    run_on_startup: bool = True  # one-shot run on boot when the database is empty

    # Optional shared secret for the manual trigger endpoint
    service_api_key: str = ""

    @property
    def has_openai(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def has_reddit_oauth(self) -> bool:
        return bool(self.reddit_client_id and self.reddit_client_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()
