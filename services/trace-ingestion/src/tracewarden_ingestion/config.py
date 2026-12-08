"""Runtime configuration via pydantic-settings (env prefix ``TW_INGESTION_``)."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _csv(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split(",") if part.strip())


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TW_INGESTION_", env_file=".env", extra="ignore", case_sensitive=False
    )

    service_name: str = "trace-ingestion"
    service_version: str = "0.1.0"
    host: str = "127.0.0.1"
    port: int = 8095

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
