"""Application configuration, loaded from environment variables / .env."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TRACEWARDEN_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "TRACEWARDEN API"
    environment: str = "development"
    debug: bool = False
    # Release version, stamped by the deployment (see
    # infrastructure/deployment/host/docker-compose.prod.yml) and surfaced
    # by /healthz so a promotion can be verified from outside the host.
    version: str = "dev"
    api_v1_prefix: str = "/api/v1"

    database_url: str = "sqlite:///./tracewarden.db"

    # Comma-separated origins for CORS. "*" is only honored outside production.
    cors_origins: str = "http://localhost:3000,http://localhost:5173"

    # Per-identity request limit (fixed one-minute window) on /api/* routes.
    # The in-process limiter is the local adapter; production uses a
    # Redis-backed limiter with the same constructor. 0 disables.
    rate_limit_per_minute: int = 600

    # API-key lifecycle
    api_key_prefix_length: int = 8

    # Commercial platform
    default_plan_slug: str = "research"
    # Path to the plan catalog; empty means the packaged config/plans.yaml.
    plan_catalog_path: str = ""
    # Secret used to sign/verify payment-provider webhooks (HMAC-SHA256).
    webhook_signing_secret: str = "local-dev-webhook-secret"
    dunning_max_attempts: int = 4

    # Payment provider: "local" (default, no credentials), "dodo" or "paystack".
    payment_provider: str = "local"
    dodo_mode: str = "test"  # "test" or "live"; selects the Dodo API host
    dodo_product_map: str = ""  # JSON: {"<plan_slug>:<interval>": "<product_id>"}
    paystack_secret_key: str = ""  # sk_test_/sk_live_...; server-side only, never client
    paystack_public_key: str = ""  # pk_test_/pk_live_...; safe for client widgets
    # PayStack dashboard "webhook signing secret" (whsec_...); when set,
    # webhook signatures are verified against it in addition to the secret key.
    paystack_webhook_secret: str = ""

    # Transactional email (Resend). Empty key disables sending; templates
    # still render so tests can assert on content without network access.
    resend_api_key: str = ""  # re_...; server-side only, never client
    email_from: str = "TRACEWARDEN <noreply@aiazimara.com>"
    # Comma-separated override for recipient routing in non-production (all
    # mail goes here when set, so staging never emails real users).
    email_override_recipient: str = ""
    # Platform-owner notifications (access requests, provisioning outcomes,
    # security events). Empty disables owner-notify sends.
    owner_notify_email: str = ""
    # Shared secret for the access-request provisioning API. When unset the
    # provisioning endpoints answer 503 (provisioning disabled).
    provision_token: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        if self.environment == "production" and "*" in origins:
            return [o for o in origins if o != "*"]
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
