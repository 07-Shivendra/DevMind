import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    secret_key: str = "dev-secret-change-me"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000"

    database_url: str = "postgresql+asyncpg://devmind:devmind@localhost:5432/devmind"

    redis_url: str = "redis://localhost:6379/0"

    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "devmind_embeddings"

    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "devmind-graph-pw"

    prometheus_url: str = "http://localhost:9090"

    grafana_url: str = "http://localhost:3001"
    grafana_api_token: str = ""

    # --- Connectors (Module: Incident Data / notifications) ---
    slack_webhook_url: str = ""  # empty = Slack notifications disabled
    slack_signing_secret: str = ""  # empty = slash-command signature verification skipped (logs a warning)

    # weighted (default, no extra deps) | cross_encoder (needs sentence-transformers/torch)
    reranker_mode: str = "weighted"

    github_token: str = ""
    github_api_url: str = "https://api.github.com"

    llm_provider: str = "anthropic"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    llm_model: str = "claude-sonnet-4-6"

    embedding_provider: str = "openai"
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536

    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14
    jwt_algorithm: str = "HS256"

    # Empty string = tracing disabled (see core/tracing.py). Set to e.g.
    # "http://otel-collector:4317" to export DevMind's own request traces.
    otel_exporter_endpoint: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    # If a real secrets manager is configured, pull its keys into the
    # environment before pydantic-settings reads them — this is what lets
    # `docs/DEPLOYMENT.md`'s "move off plain k8s Secret objects" step work
    # without changing how every other line of this app reads config (still
    # just `settings.whatever`, sourced from env either way). See
    # core/secrets.py for the provider implementations and why this lookup
    # happens once at startup, not per-request.
    provider_name = os.environ.get("SECRETS_PROVIDER", "env")
    if provider_name != "env":
        from app.core.secrets import get_secrets_provider

        provider = get_secrets_provider()
        # Only fills in keys not already set (e.g. by k8s env directly) —
        # explicit environment variables always win over the secrets
        # manager, so a developer can override one value locally without
        # fighting the provider.
        for key in Settings.model_fields:
            env_key = key.upper()
            if env_key not in os.environ:
                value = provider.get(env_key)
                if value:
                    os.environ[env_key] = value

    return Settings()
