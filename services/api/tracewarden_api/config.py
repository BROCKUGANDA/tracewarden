"""Application configuration, loaded from environment variables / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_LOCAL_WEBHOOK_SECRET_KEY = "local-dev-webhook-encryption-key-change-before-deploy"
_LOCAL_WEBHOOK_SIGNING_SECRET = "local-dev-webhook-secret"

# Investigation report format version, independent of the release version.
REPORT_VERSION = "1.0"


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

    # Comma-separated origins for CORS. "*" is never honored (see cors_origin_list).
    cors_origins: str = "http://localhost:3000,http://localhost:5173"
    # Public web origin used for links in transactional email.
    public_app_url: str = "http://localhost:3000"

    # Per-identity request limit (fixed one-minute window) on /api/* routes.
    # A tenant-wide bucket also applies after successful authentication. 0 disables.
    rate_limit_per_minute: int = 600
    rate_limit_backend: Literal["memory", "redis"] = "memory"
    redis_url: str = ""
    redis_connect_timeout_seconds: float = Field(default=1.0, ge=0.1, le=5.0)
    redis_socket_timeout_seconds: float = Field(default=1.0, ge=0.1, le=5.0)
    max_request_body_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)

    # Private trace-normalization service. Both values are empty when the
    # adapter-ingestion capability is not deployed.
    trace_ingestion_url: str = ""
    trace_ingestion_internal_secret: str = Field(default="", repr=False)
    trace_ingestion_timeout_seconds: float = Field(default=10.0, ge=0.1, le=60.0)
    trace_ingestion_max_response_bytes: int = Field(
        default=16 * 1024 * 1024, ge=1024, le=64 * 1024 * 1024
    )
    trace_ingestion_ca_bundle: str = ""
    trace_ingestion_lease_seconds: int = Field(default=60, ge=30, le=600)

    # Root for foundry-generated benchmark artifacts (per-tenant subdirs).
    benchmark_root: str = "benchmarks-generated"

    # Warden Intelligence Assistant model adapter. Empty URL selects the
    # deterministic local adapter; no LLM credential is required or assumed.
    assistant_model_url: str = ""
    assistant_model_key: str = Field(default="", repr=False)
    assistant_model_name: str = "default"

    # API-key lifecycle
    api_key_prefix_length: int = 8

    # Analytics store (ClickHouse HTTP interface). Empty selects the bounded
    # in-process local adapter; the API holds no ClickHouse driver dependency.
    clickhouse_url: str = ""
    clickhouse_timeout_seconds: float = Field(default=5.0, ge=0.1, le=60.0)

    # OIDC SSO. All three are empty when SSO is not deployed; the endpoints
    # refuse clearly instead of fabricating an identity flow.
    oidc_issuer_url: str = ""
    oidc_client_id: str = ""
    oidc_client_secret: str = Field(default="", repr=False)

    # Commercial platform
    default_plan_slug: str = "research"
    # Seconds between subscription expiry sweeps (ended trials, lapsed
    # cancellations). 0 disables the background loop; the sweep still runs at
    # startup.
    subscription_expiry_interval_seconds: float = Field(default=300.0, ge=0)
    # Path to the plan catalog; empty means the packaged config/plans.yaml.
    plan_catalog_path: str = ""
    # Secret used to sign/verify payment-provider webhooks (HMAC-SHA256).
    webhook_signing_secret: str = Field(default=_LOCAL_WEBHOOK_SIGNING_SECRET, repr=False)

    # Gamma (Bittensor service credits) reads for the public balance endpoint.
    # The SDK is a lazy optional dependency (see services/gamma.py).
    gamma_network: str = "test"
    gamma_netuid: int = 693
    gamma_service_hotkey: str = "5GuRswcCUpJGSvaGQu9hhpBm9HEcJDHzXKJY5Xv4ehQhHKHH"
    # TAO EVM contracts (routers/tao.py): public RPC reads; tx building is
    # unsigned (wallets sign), so no key material lives in the API.
    tao_evm_rpc_url_test: str = "https://test.chain.opentensor.ai"
    tao_evm_rpc_url_mainnet: str = "https://lite.chain.opentensor.ai"
    tao_default_chain_id: int = 945
    tao_default_netuid: int = 693
    webhook_secret_encryption_key: str = Field(
        default=_LOCAL_WEBHOOK_SECRET_KEY, min_length=32, max_length=512
    )
    webhook_delivery_mode: Literal["disabled", "local", "http"] = "disabled"
    webhook_delivery_poll_seconds: float = Field(default=1.0, ge=0.1, le=60.0)
    webhook_delivery_lease_seconds: int = Field(default=60, ge=60, le=300)
    webhook_delivery_batch_size: int = Field(default=100, ge=1, le=500)
    dunning_max_attempts: int = 4

    # Payment provider: "local" (default, no credentials), "dodo" or "paystack".
    payment_provider: str = "local"
    dodo_mode: str = "test"  # "test" or "live"; selects the Dodo API host
    dodo_product_map: str = ""  # JSON: {"<plan_slug>:<interval>": "<product_id>"}
    paystack_secret_key: str = Field(default="", repr=False)  # sk_test_/sk_live_...; server-side only, never client
    paystack_public_key: str = ""  # pk_test_/pk_live_...; safe for client widgets
    # PayStack dashboard "webhook signing secret" (whsec_...); when set,
    # webhook signatures are verified against it in addition to the secret key.
    paystack_webhook_secret: str = Field(default="", repr=False)

    # Transactional email (Resend). Empty key disables sending; templates
    # still render so tests can assert on content without network access.
    resend_api_key: str = Field(default="", repr=False)  # re_...; server-side only, never client
    # The From address must belong to a domain verified in Resend.
    email_from: str = ""
    # Optional support inbox; leave unset to use the verified sender address.
    email_reply_to: str = ""
    # Comma-separated override for recipient routing in non-production (all
    # mail goes here when set, so staging never emails real users).
    email_override_recipient: str = ""
    # Platform-owner notifications (access requests, provisioning outcomes,
    # security events). Empty disables owner-notify sends.
    owner_notify_email: str = ""
    email_outbox_interval_seconds: float = Field(default=5.0, ge=0.1, le=60.0)
    email_outbox_batch_size: int = Field(default=20, ge=1, le=100)
    email_outbox_max_attempts: int = Field(default=5, ge=1, le=10)
    # Shared secret for the access-request provisioning API. When unset the
    # provisioning endpoints answer 503 (provisioning disabled).
    provision_token: str = Field(default="", repr=False)

    @model_validator(mode="after")
    def validate_security_runtime_settings(self) -> Settings:
        app_url = urlsplit(self.public_app_url)
        if (
            app_url.scheme not in {"http", "https"}
            or not app_url.hostname
            or app_url.username
            or app_url.password
            or app_url.query
            or app_url.fragment
        ):
            raise ValueError(
                "TRACEWARDEN_PUBLIC_APP_URL must be an HTTP(S) URL without credentials, query, or fragment."
            )
        if self.environment.casefold() == "production" and app_url.scheme != "https":
            raise ValueError("TRACEWARDEN_PUBLIC_APP_URL must use HTTPS in production.")
        if self.resend_api_key and not self.email_from.strip():
            raise ValueError("TRACEWARDEN_EMAIL_FROM is required when Resend is configured.")
        # PaaS URLs (Render etc.) use postgresql://, which SQLAlchemy maps to
        # the psycopg2 dialect; this deployment installs psycopg v3 via the
        # `postgres` extra, so pin the +psycopg dialect explicitly.
        if self.database_url.startswith("postgresql://"):
            self.database_url = "postgresql+psycopg://" + self.database_url[len("postgresql://") :]
        elif self.database_url.startswith("postgres://"):
            self.database_url = "postgresql+psycopg://" + self.database_url[len("postgres://") :]
        if (
            self.environment.casefold() == "production"
            and self.webhook_secret_encryption_key == _LOCAL_WEBHOOK_SECRET_KEY
        ):
            raise ValueError(
                "TRACEWARDEN_WEBHOOK_SECRET_ENCRYPTION_KEY must be set in production."
            )
        if self.rate_limit_backend == "redis":
            parsed_redis_url = urlsplit(self.redis_url)
            if (
                parsed_redis_url.scheme not in {"redis", "rediss"}
                or not parsed_redis_url.hostname
            ):
                raise ValueError(
                    "TRACEWARDEN_REDIS_URL must include a redis:// or rediss:// host."
                )
            if self.environment.casefold() == "production" and not parsed_redis_url.password:
                raise ValueError(
                    "TRACEWARDEN_REDIS_URL must include Redis authentication in production."
                )
        elif self.environment.casefold() == "production" and self.rate_limit_per_minute > 0:
            raise ValueError(
                "TRACEWARDEN_RATE_LIMIT_BACKEND=redis is required in production."
            )
        if self.environment.casefold() == "production" and self.webhook_signing_secret in {
            "",
            _LOCAL_WEBHOOK_SIGNING_SECRET,
            "local-dev",
        }:
            raise ValueError(
                "TRACEWARDEN_WEBHOOK_SIGNING_SECRET must be set in production."
            )
        oidc_values = (
            self.oidc_issuer_url,
            self.oidc_client_id,
            self.oidc_client_secret,
        )
        if any(oidc_values) and not all(oidc_values):
            raise ValueError(
                "TRACEWARDEN_OIDC_ISSUER_URL, TRACEWARDEN_OIDC_CLIENT_ID and "
                "TRACEWARDEN_OIDC_CLIENT_SECRET must be set together."
            )
        if self.oidc_issuer_url:
            issuer = urlsplit(self.oidc_issuer_url)
            if (
                issuer.scheme not in {"http", "https"}
                or not issuer.hostname
                or issuer.username
                or issuer.password
                or issuer.query
                or issuer.fragment
            ):
                raise ValueError(
                    "TRACEWARDEN_OIDC_ISSUER_URL must be an https origin optionally with a path."
                )
            if (
                self.environment.casefold() == "production"
                and issuer.scheme.casefold() != "https"
            ):
                raise ValueError(
                    "TRACEWARDEN_OIDC_ISSUER_URL must use https in production."
                )
        if self.clickhouse_url:
            ch_url = urlsplit(self.clickhouse_url)
            if (
                ch_url.scheme not in {"http", "https"}
                or not ch_url.hostname
                or ch_url.username
                or ch_url.password
                or ch_url.path not in {"", "/"}
                or ch_url.query
                or ch_url.fragment
            ):
                raise ValueError(
                    "TRACEWARDEN_CLICKHOUSE_URL must be an origin without credentials or a path."
                )
        if bool(self.trace_ingestion_url) != bool(self.trace_ingestion_internal_secret):
            raise ValueError(
                "TRACEWARDEN_TRACE_INGESTION_URL and "
                "TRACEWARDEN_TRACE_INGESTION_INTERNAL_SECRET must be set together."
            )
        if self.trace_ingestion_internal_secret and len(
            self.trace_ingestion_internal_secret.encode("utf-8")
        ) < 32:
            raise ValueError(
                "TRACEWARDEN_TRACE_INGESTION_INTERNAL_SECRET must be at least 32 bytes."
            )
        if self.trace_ingestion_lease_seconds <= self.trace_ingestion_timeout_seconds + 5:
            raise ValueError(
                "TRACEWARDEN_TRACE_INGESTION_LEASE_SECONDS must exceed the service timeout by at least five seconds."
            )
        if self.trace_ingestion_url:
            ingestion_url = urlsplit(self.trace_ingestion_url)
            if (
                ingestion_url.scheme not in {"http", "https"}
                or not ingestion_url.hostname
                or ingestion_url.username
                or ingestion_url.password
                or ingestion_url.path not in {"", "/"}
                or ingestion_url.query
                or ingestion_url.fragment
            ):
                raise ValueError(
                    "TRACEWARDEN_TRACE_INGESTION_URL must be an origin without credentials or a path."
                )
            if (
                self.environment.casefold() == "production"
                and ingestion_url.scheme != "https"
            ):
                raise ValueError(
                    "TRACEWARDEN_TRACE_INGESTION_URL must use HTTPS in production."
                )
            if self.environment.casefold() == "production":
                if not self.trace_ingestion_ca_bundle or not Path(
                    self.trace_ingestion_ca_bundle
                ).is_file():
                    raise ValueError(
                        "TRACEWARDEN_TRACE_INGESTION_CA_BUNDLE must reference a mounted CA file in production."
                    )
        if self.environment.casefold() == "production" and self.payment_provider == "local":
            raise ValueError(
                "payment_provider must not be 'local' in production; configure "
                "a real provider (paystack/dodo) or disable billing"
            )
        if self.environment.casefold() == "production":
            # The class defaults point at the Bittensor test network. A
            # production deployment must name its network and subnet
            # explicitly instead of silently reading testnet balances.
            if self.gamma_network.strip().casefold() in {"", "test", "local"}:
                raise ValueError(
                    "TRACEWARDEN_GAMMA_NETWORK must name the mainnet network "
                    "(finney) in production."
                )
            if "gamma_netuid" not in self.model_fields_set or self.gamma_netuid <= 0:
                raise ValueError(
                    "TRACEWARDEN_GAMMA_NETUID must be set explicitly in production."
                )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        # Credentials are allowed, so "*" is never honored in any environment:
        # a wildcard origin would let any site call the API with a stolen key.
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        return [o for o in origins if o != "*"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
