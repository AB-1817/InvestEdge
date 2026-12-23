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
    chat_model: str = Field(default="llama-3.3-70b-versatile", alias="CHAT_MODEL")
    chat_max_tokens: int = Field(default=1024, ge=64, le=1024, alias="CHAT_MAX_TOKENS")
    cors_origins: Optional[str] = Field(default=None, alias="CORS_ORIGINS")
    rag_admin_token: Optional[str] = Field(default=None, alias="RAG_ADMIN_TOKEN")
    redis_url: Optional[str] = Field(default=None, alias="REDIS_URL")
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5, alias="TRUSTED_PROXY_HOPS")
    max_body_bytes: int = Field(default=1_048_576, alias="MAX_BODY_BYTES")

    # Market data providers (see backend/data/LICENSING.md)
    upstox_access_token: Optional[str] = Field(default=None, alias="UPSTOX_ACCESS_TOKEN")
    angel_api_key: Optional[str] = Field(default=None, alias="ANGEL_API_KEY")
    angel_client_code: Optional[str] = Field(default=None, alias="ANGEL_CLIENT_CODE")
    angel_pin: Optional[str] = Field(default=None, alias="ANGEL_PIN")
    angel_totp_secret: Optional[str] = Field(default=None, alias="ANGEL_TOTP_SECRET")
    # Dev-only escape hatch. Ignored (and refused) when ENVIRONMENT=production.
    allow_yfinance: bool = Field(default=True, alias="ALLOW_YFINANCE")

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
        if not s.groq_keys:
            missing.append("GROQ_API_KEY")
        if not s.cors_origins:
            missing.append("CORS_ORIGINS")
        if not s.redis_url:
            missing.append("REDIS_URL")
        if not (s.upstox_configured or s.angel_configured):
            missing.append("UPSTOX_ACCESS_TOKEN (or ANGEL_API_KEY/ANGEL_CLIENT_CODE/ANGEL_PIN/ANGEL_TOTP_SECRET)")
        if missing:
            raise RuntimeError("Missing required environment variables: " + ", ".join(missing))
        return
    if not s.groq_keys:
        logger.warning("GROQ_API_KEY is not set: LLM features will return errors.")
    if not s.redis_url:
        logger.warning("REDIS_URL is not set: using per-process in-memory rate limiting (development only).")
    if not (s.upstox_configured or s.angel_configured):
        if s.allow_yfinance:
            logger.warning("No licensed market-data provider configured: using yfinance (development only, "
                           "not licensed for redistribution).")
        else:
            logger.warning("No market-data provider configured and ALLOW_YFINANCE=false: market data will be unavailable.")
    if not s.rag_admin_token:
        logger.warning("RAG_ADMIN_TOKEN is not set: the ingestion endpoint is disabled.")


def testing() -> bool:
    return os.getenv("TESTING", "0") == "1" or bool(os.getenv("PYTEST_CURRENT_TEST"))
