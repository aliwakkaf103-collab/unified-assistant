from __future__ import annotations

from app.envutil import env_float, env_int
import os
from dataclasses import dataclass

INSECURE_SECRET_KEYS = {
    "",
    "dev-secret-change-in-production",
    "change-me-in-production-use-secret-manager",
    "replace-with-64-char-random-secret-before-staging-or-production",
    "secret",
    "changeme",
}


def text_only_pilot() -> bool:
    """Pilot-only voice fence. Any non-empty value other than false keeps it on."""
    return os.getenv("A30_TEXT_ONLY_PILOT", "").strip().lower() not in {"", "false", "0", "no", "off"}


def require_rex_receipt_mode() -> str:
    """An isolated Rex target must declare its receipt posture explicitly."""
    mode = os.getenv("A30_PILOT_RECEIPT_MODE", "").strip().lower()
    if mode not in {"active", "safe_stop"}:
        raise RuntimeError("Set A30_PILOT_RECEIPT_MODE explicitly to active or safe_stop on every Rex target")
    return mode


@dataclass(frozen=True)
class Settings:
    app_env: str = os.getenv("APP_ENV", "production")
    secret_key: str = os.getenv("APP_SECRET_KEY", "dev-secret-change-in-production")
    access_token_ttl_seconds: int = env_int("ACCESS_TOKEN_TTL_SECONDS", 900)
    refresh_token_ttl_seconds: int = env_int("REFRESH_TOKEN_TTL_SECONDS", 2592000)
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./ai_platform.db")
    redis_url: str = os.getenv("REDIS_URL", "redis://redis:6379/0")
    cors_allowed_origins: str = os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    cookie_secure: bool = os.getenv("COOKIE_SECURE", "").lower() in {"1", "true", "yes"}
    cookie_samesite: str = os.getenv("COOKIE_SAMESITE", "lax")
    model_provider: str = os.getenv("MODEL_PROVIDER", "auto").lower()
    worker_poll_interval: float = env_float("WORKER_POLL_INTERVAL_SECONDS", 2)
    heartbeat_stale_seconds: int = env_int("AGENT_HEARTBEAT_STALE_SECONDS", 90)

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def is_staging_or_prod(self) -> bool:
        return self.app_env.lower() in {"production", "staging"}

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith(("postgresql://", "postgres://"))

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def effective_cookie_secure(self) -> bool:
        return self.cookie_secure or self.is_staging_or_prod


def validate_security_config(cfg: Settings | None = None) -> None:
    """Fail-closed validation for production secrets, CORS, database, and real model providers."""
    s = cfg or settings
    app_env = os.getenv("APP_ENV", s.app_env).lower()
    secret_key = os.getenv("APP_SECRET_KEY", s.secret_key)
    cors_raw = os.getenv("CORS_ALLOWED_ORIGINS", s.cors_allowed_origins)
    origins = [o.strip() for o in cors_raw.split(",") if o.strip()]

    if "*" in origins:
        raise RuntimeError("Wildcard '*' in CORS_ALLOWED_ORIGINS is forbidden when allow_credentials=True.")

    samesite = os.getenv("COOKIE_SAMESITE", s.cookie_samesite).strip().lower()
    if samesite not in {"lax", "strict", "none"}:
        # Starlette rejects any other value at set_cookie time, which would turn
        # every login into a 500 instead of failing at startup.
        raise RuntimeError("COOKIE_SAMESITE must be 'lax', 'strict', or 'none'.")
    if samesite == "none" and app_env in {"production", "staging"} and os.getenv("COOKIE_SECURE", "true").lower() in {"0", "false", "no"}:
        raise RuntimeError("COOKIE_SAMESITE=none requires Secure cookies.")

    if app_env in {"production", "staging"}:
        if secret_key in INSECURE_SECRET_KEYS or len(secret_key) < 32:
            raise RuntimeError(
                "APP_SECRET_KEY must be a strong random secret (>= 32 chars) in staging/production."
            )
        if not origins:
            raise RuntimeError("CORS_ALLOWED_ORIGINS must explicitly list allowed origins in staging/production.")
        db_url = os.getenv("DATABASE_URL", s.database_url)
        if not db_url.startswith(("postgresql://", "postgres://")):
            raise RuntimeError("PostgreSQL DATABASE_URL is mandatory in staging/production.")

        # API startup must not succeed with a model configuration that can only
        # return deterministic mock output. The worker has the same provider
        # requirement; enforcing it here prevents a partially healthy deployment.
        provider = os.getenv("MODEL_PROVIDER", s.model_provider or "auto").strip().lower()
        provider_keys = {
            "openai": bool(os.getenv("OPENAI_API_KEY", "").strip()),
            "gemini": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        }
        if provider not in {"auto", "openai", "gemini"}:
            raise RuntimeError("MODEL_PROVIDER must be 'auto', 'openai', or 'gemini' in staging/production.")
        if provider == "auto" and not any(provider_keys.values()):
            raise RuntimeError("At least one real model provider key (OPENAI_API_KEY or GEMINI_API_KEY) is required.")
        if provider in provider_keys and not provider_keys[provider]:
            raise RuntimeError(f"MODEL_PROVIDER='{provider}' requires its matching API key.")


settings = Settings()
