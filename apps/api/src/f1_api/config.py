from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+asyncpg://f1:f1@localhost:5432/f1"
    # Connections kept open per process. Serverless runs many small processes: use 1 or 2 there.
    db_pool_size: int = 10
    # "off" or empty = no Redis: caches, locks and rate limits live in this process, and live
    # timing is off.
    redis_url: str = "redis://localhost:6379/0"
    auth_issuer: str = "http://localhost:3000"
    auth_jwks_url: str = "http://localhost:3000/api/auth/jwks"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    # Extra origins as one regex matched against the whole Origin (e.g. Vercel preview deployments).
    # Empty = off. Only use a pattern whose host part only you can create.
    cors_origin_regex: str = ""
    sentry_dsn: str = ""
    # X-Forwarded-For entries appended by our proxies. Railway sends "<client>, <edge>" = 2;
    # Vercel replaces the header with the client alone = 1.
    trusted_proxy_hops: int = 0
    # Shared with the web server: when set, X-F1-Client-IP is trusted on requests that carry
    # this value in X-F1-Proxy-Secret. Empty = off (rate limits use the socket/forwarded IP).
    internal_proxy_secret: str = ""
    # Telemetry object storage (S3-compatible). Empty bucket = telemetry disabled (cost-free).
    s3_endpoint: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = ""
    otlp_endpoint: str = Field(default="", validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT")
    # Claude strategy explanations. Empty key = deterministic summaries only (cost-free).
    anthropic_api_key: str = ""
    ai_model: str = "claude-opus-5-5"
    ai_daily_budget_calls: int = 200
    # Notifications: all off by default. Email is sent by the worker; the API never holds the
    # Resend key, it only reports whether email is available.
    vapid_public_key: str = ""
    unsubscribe_secret: str = ""
    email_provider: str = ""
    # Exact extra push hosts beyond the known push services (e2e fake endpoints).
    push_extra_hosts: list[str] = Field(default_factory=list)
    # Seconds public, non-personal GET responses are served from Redis. 0 = off.
    response_cache_ttl: int = 30

    @field_validator("redis_url")
    @classmethod
    def _off_is_empty(cls, value: str) -> str:
        # Some hosting dashboards refuse to store an empty value.
        return "" if value.strip().lower() == "off" else value


@lru_cache
def get_settings() -> Settings:
    return Settings()
