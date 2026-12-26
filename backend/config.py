"""Typed settings. Required values are enforced at startup via validate_for_startup()."""
import logging
import os
from functools import lru_cache
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("investedge.config")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = Field(default="development", alias="ENVIRONMENT")
    groq_api_key: Optional[str] = Field(default=None, alias="GROQ_API_KEY")
    groq_api_key_2: Optional[str] = Field(default=None, alias="GROQ_API_KEY_2")
    chat_model: str = Field(default="openai/gpt-oss-120b", alias="CHAT_MODEL")
    # Optional fallback provider, tried only when Groq is rate limited, failing or has no key.
    gemini_api_key: Optional[str] = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")
    chat_max_tokens: int = Field(default=1024, ge=64, le=1024, alias="CHAT_MAX_TOKENS")
    cors_origins: Optional[str] = Field(default=None, alias="CORS_ORIGINS")
    redis_url: Optional[str] = Field(default=None, alias="REDIS_URL")
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5, alias="TRUSTED_PROXY_HOPS")
    max_body_bytes: int = Field(default=1_048_576, alias="MAX_BODY_BYTES")

    log_format: str = Field(default="json", pattern="^(json|text)$", alias="LOG_FORMAT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    sentry_dsn: Optional[str] = Field(default=None, alias="SENTRY_DSN")
    sentry_traces_sample_rate: float = Field(default=0.0, ge=0.0, le=1.0, alias="SENTRY_TRACES_SAMPLE_RATE")
    otel_exporter_otlp_endpoint: Optional[str] = Field(default=None, alias="OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
    otel_service_name: str = Field(default="investedge-api", alias="OTEL_SERVICE_NAME")
    release: Optional[str] = Field(default=None, alias="RELEASE")

    # RAG embeddings: local ONNX model; the vector store is fixed at 384 dimensions.
    embedding_model: str = Field(default="BAAI/bge-small-en-v1.5", alias="EMBEDDING_MODEL")
    embedding_cache_dir: Optional[str] = Field(default=None, alias="EMBEDDING_CACHE_DIR")
    rag_min_score: float = Field(default=0.68, ge=0.0, le=1.0, alias="RAG_MIN_SCORE")

    # Database. Production: Postgres 15+ with pgvector, e.g. postgresql+asyncpg://user:pw@host/db
    database_url: Optional[str] = Field(default=None, alias="DATABASE_URL")

    # Auth (Supabase) and per-user features
    supabase_url: Optional[str] = Field(default=None, alias="SUPABASE_URL")
    supabase_anon_key: Optional[str] = Field(default=None, alias="SUPABASE_ANON_KEY")
    supabase_jwt_secret: Optional[str] = Field(default=None, alias="SUPABASE_JWT_SECRET")  # legacy HS256 projects only
    broker_token_key: Optional[str] = Field(default=None, alias="BROKER_TOKEN_KEY")  # Fernet key
    daily_llm_token_budget: int = Field(default=50_000, ge=0, alias="DAILY_LLM_TOKEN_BUDGET")
    upstox_client_id: Optional[str] = Field(default=None, alias="UPSTOX_CLIENT_ID")
    upstox_client_secret: Optional[str] = Field(default=None, alias="UPSTOX_CLIENT_SECRET")
    upstox_redirect_uri: Optional[str] = Field(default=None, alias="UPSTOX_REDIRECT_URI")

    # Market data providers (see backend/data/LICENSING.md)
    upstox_access_token: Optional[str] = Field(default=None, alias="UPSTOX_ACCESS_TOKEN")
    angel_api_key: Optional[str] = Field(default=None, alias="ANGEL_API_KEY")
    angel_client_code: Optional[str] = Field(default=None, alias="ANGEL_CLIENT_CODE")
    angel_pin: Optional[str] = Field(default=None, alias="ANGEL_PIN")
    angel_totp_secret: Optional[str] = Field(default=None, alias="ANGEL_TOTP_SECRET")
    # Dev-only escape hatch. Ignored (and refused) when ENVIRONMENT=production.
    allow_yfinance: bool = Field(default=True, alias="ALLOW_YFINANCE")
    # Market headlines from publisher RSS feeds (news_feeds.py). Terms not yet reviewed; set false to disable.
    publisher_rss_news: bool = Field(default=True, alias="PUBLISHER_RSS_NEWS")
    amfi_funds: bool = Field(default=True, alias="AMFI_FUNDS")
    sebi_ipos: bool = Field(default=True, alias="SEBI_IPOS")

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def angel_configured(self) -> bool:
        return all([self.angel_api_key, self.angel_client_code, self.angel_pin, self.angel_totp_secret])

    @property
    def upstox_configured(self) -> bool:
        return bool(self.upstox_access_token)

    @property
    def gemini_keys(self) -> List[str]:
        return [self.gemini_api_key.strip()] if self.gemini_api_key and self.gemini_api_key.strip() else []

    @property
    def groq_keys(self) -> List[str]:
        return [k.strip() for k in (self.groq_api_key, self.groq_api_key_2) if k and k.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()


def validate_for_startup(settings: Optional[Settings] = None) -> None:
    """Raise RuntimeError if required configuration is missing; warn on dev gaps."""
    s = settings or get_settings()
    if s.is_production:
        missing = []
        if not (s.groq_keys or s.gemini_keys):
            missing.append("GROQ_API_KEY (or GEMINI_API_KEY)")
        if not s.cors_origins:
            missing.append("CORS_ORIGINS")
        if not s.redis_url:
            missing.append("REDIS_URL")
        if not (s.database_url or "").startswith("postgres"):
            missing.append("DATABASE_URL (must be postgresql://...)")
        for name, val in (("SUPABASE_URL", s.supabase_url), ("SUPABASE_ANON_KEY", s.supabase_anon_key),
                          ("BROKER_TOKEN_KEY", s.broker_token_key)):
            if not val:
                missing.append(name)
        if not (s.upstox_configured or s.angel_configured):
            missing.append("UPSTOX_ACCESS_TOKEN (or ANGEL_API_KEY/ANGEL_CLIENT_CODE/ANGEL_PIN/ANGEL_TOTP_SECRET)")
        if missing:
            raise RuntimeError("Missing required environment variables: " + ", ".join(missing))
        return
    if not (s.groq_keys or s.gemini_keys):
        logger.warning("Neither GROQ_API_KEY nor GEMINI_API_KEY is set: LLM features will return errors.")
    if not s.redis_url:
        logger.warning("REDIS_URL is not set: using per-process in-memory rate limiting (development only).")
    if not (s.upstox_configured or s.angel_configured):
        if s.allow_yfinance:
            logger.warning("No licensed market-data provider configured: using yfinance (development only, "
                           "not licensed for redistribution).")
        else:
            logger.warning("No market-data provider configured and ALLOW_YFINANCE=false: market data will be unavailable.")
    if not s.database_url:
        logger.warning("DATABASE_URL is not set: using a local SQLite file (development only). "
                       "RAG/pgvector features need Postgres and will answer 503.")
    if not s.supabase_url:
        logger.warning("SUPABASE_URL is not set: every protected endpoint will answer 503 (authentication unavailable).")
    if not s.broker_token_key:
        logger.warning("BROKER_TOKEN_KEY is not set: storing broker tokens is disabled.")


def testing() -> bool:
    return os.getenv("TESTING", "0") == "1" or bool(os.getenv("PYTEST_CURRENT_TEST"))
