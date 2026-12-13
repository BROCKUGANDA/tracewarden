"""Runtime configuration via pydantic-settings (env prefix ``TW_INGESTION_``)."""

from __future__ import annotations

import ipaddress
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _csv(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split(",") if part.strip())


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TW_INGESTION_", env_file=".env", extra="ignore", case_sensitive=False
    )

    service_name: str = "trace-ingestion"
    service_version: str = "0.1.0"
    environment: str = "development"
    host: str = "127.0.0.1"
    port: int = 8095

    # Private API-to-service authentication and multi-replica replay protection.
    internal_auth_secret: str = Field(default="", repr=False)
    redis_url: str = ""
    internal_auth_max_clock_skew_seconds: int = Field(default=60, ge=1, le=300)
    max_response_bytes: int = Field(default=16 * 1024 * 1024, ge=1024, le=64 * 1024 * 1024)
    tls_cert_file: Path | None = None
    tls_key_file: Path | None = None

    # Storage
    storage_root: Path = Field(default=Path(".tracewarden/ingestion"))
    storage_backend: str = "local"  # local | memory | s3 (see storage.py)

    # Limits / parser hardening
    max_payload_bytes: int = 8 * 1024 * 1024
    max_events: int = 10_000
    max_json_depth: int = 64
    max_string_length: int = 1_000_000
    max_parent_depth: int = 256

    # Schema
    supported_schema_majors: str = "1"

    # Redaction / data minimization
    redaction_enabled: bool = True
    redaction_categories: str = (
        "private_keys,credentials,api_keys,bearer_tokens,jwt,emails,internal_urls,high_entropy"
    )
    redaction_min_entropy: float = 4.0
    redaction_min_length: int = 20
    redaction_internal_suffixes: str = ".internal,.local,.corp,.lan,.cluster.local,.svc"
    redaction_internal_cidrs: str = "10.,192.168.,172.16.,172.17.,172.18.,172.19.,172.20.,172.21.,172.22.,172.23.,172.24.,172.25.,172.26.,172.27.,172.28.,172.29.,172.30.,172.31."

    # Prompt-injection quarantine
    quarantine_enabled: bool = True
    quarantine_classification: str = "restricted"

    # Rate limiting (per tenant, per process; see ratelimit.py for the Redis seam)
    rate_limit_per_minute: int = 120
    rate_limit_burst: int = 40

    # Resumable uploads
    upload_chunk_bytes: int = 1024 * 1024
    upload_session_ttl_seconds: int = 3600
    upload_max_bytes: int | None = None  # defaults to max_payload_bytes

    # Tenancy
    tenant_header: str = "x-tenant-id"
    default_tenant: str = "default"

    # Data classification ceiling for the deployment
    max_data_classification: str = "restricted"

    def validate_bind_host(self, host: str) -> None:
        secret_length = len(self.internal_auth_secret.encode("utf-8"))
        if self.internal_auth_secret and secret_length < 32:
            raise ValueError("TW_INGESTION_INTERNAL_AUTH_SECRET must be at least 32 bytes")

        try:
            is_loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            is_loopback = host.casefold() == "localhost"

        if not is_loopback:
            if self.rate_limit_per_minute <= 0:
                raise ValueError(
                    "TW_INGESTION_RATE_LIMIT_PER_MINUTE must be positive when binding beyond loopback"
                )
            if not self.internal_auth_secret:
                raise ValueError(
                    "TW_INGESTION_INTERNAL_AUTH_SECRET is required when binding beyond loopback"
                )
            parsed_redis_url = urlsplit(self.redis_url)
            if parsed_redis_url.scheme not in {"redis", "rediss"} or not parsed_redis_url.hostname:
                raise ValueError(
                    "TW_INGESTION_REDIS_URL must configure shared replay protection when binding beyond loopback"
                )
        if bool(self.tls_cert_file) != bool(self.tls_key_file):
            raise ValueError("TW_INGESTION_TLS_CERT_FILE and TW_INGESTION_TLS_KEY_FILE must be set together")
        if self.environment.casefold() == "production" and not is_loopback:
            if not self.tls_cert_file or not self.tls_key_file:
                raise ValueError(
                    "TLS certificate and key are required for non-loopback production service binding"
                )
            if not self.tls_cert_file.is_file() or not self.tls_key_file.is_file():
                raise ValueError("configured ingestion TLS certificate and key files must exist")
        elif self.redis_url:
            parsed_redis_url = urlsplit(self.redis_url)
            if parsed_redis_url.scheme not in {"redis", "rediss"} or not parsed_redis_url.hostname:
                raise ValueError("TW_INGESTION_REDIS_URL must include a redis:// or rediss:// host")
        return None

    @model_validator(mode="after")
    def validate_private_service_settings(self) -> Settings:
        self.validate_bind_host(self.host)
        return self

    @property
    def supported_majors(self) -> frozenset[str]:
        return frozenset(_csv(self.supported_schema_majors)) or frozenset({"1"})

    @property
    def redaction_category_set(self) -> frozenset[str]:
        return frozenset(_csv(self.redaction_categories))

    @property
    def internal_suffixes(self) -> tuple[str, ...]:
        return _csv(self.redaction_internal_suffixes)

    @property
    def internal_cidr_prefixes(self) -> tuple[str, ...]:
        return _csv(self.redaction_internal_cidrs)

    @property
    def effective_upload_max_bytes(self) -> int:
        return self.upload_max_bytes or self.max_payload_bytes
