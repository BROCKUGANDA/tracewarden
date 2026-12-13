from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from tracewarden_ingestion.api.app import create_app
from tracewarden_ingestion.config import Settings
from tracewarden_ingestion.internal_auth import request_signature, response_signature

SECRET = "tracewarden-test-secret-value-with-32-bytes-minimum"


def _request_headers(body: bytes, tenant_id: str, nonce: str, timestamp: int | None = None):
    timestamp = int(time.time()) if timestamp is None else timestamp
    timestamp_text = str(timestamp)
    return {
        "Content-Type": "application/json",
        "X-Tracewarden-Tenant": tenant_id,
        "X-Tracewarden-Timestamp": timestamp_text,
        "X-Tracewarden-Nonce": nonce,
        "X-Tracewarden-Signature": request_signature(
            SECRET,
            method="POST",
            path="/api/v1/traces",
            tenant_id=tenant_id,
            timestamp=timestamp_text,
            nonce=nonce,
            body=body,
        ),
    }


def _client():
    settings = Settings(storage_backend="memory", internal_auth_secret=SECRET)
    app = create_app(settings)
    return TestClient(app, raise_server_exceptions=False)


def test_signed_request_tenant_overrides_unsigned_tenant_header():
    payload = {
        "trace_id": "signed-trace",
        "source_system": "unit-test",
        "events": [
            {
                "event_id": "signed-event",
                "timestamp": "2026-01-01T00:00:00Z",
                "actor": "agent",
                "action": "tool.call",
            }
        ],
    }
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")

    with _client() as client:
        headers = _request_headers(body, "tenant-signed", "nonce-signed-00000001")
        headers["X-Tenant-Id"] = "tenant-unsigned"
        response = client.post("/api/v1/traces", content=body, headers=headers)

        assert response.status_code == 201, response.text
        assert response.json()["normalized_trace"]["trace_id"] == "signed-trace"
        assert response.headers["X-Tracewarden-Response-Signature"] == response_signature(
            SECRET,
            nonce="nonce-signed-00000001",
            status_code=response.status_code,
            body=response.content,
        )

        status_path = "/api/v1/traces/signed-trace"
        timestamp = str(int(time.time()))
        nonce = "nonce-status-00000001"
        status_headers = {
            "X-Tracewarden-Tenant": "tenant-signed",
            "X-Tracewarden-Timestamp": timestamp,
            "X-Tracewarden-Nonce": nonce,
            "X-Tracewarden-Signature": request_signature(
                SECRET,
                method="GET",
                path=status_path,
                tenant_id="tenant-signed",
                timestamp=timestamp,
                nonce=nonce,
                body=b"",
            ),
            "X-Tenant-Id": "tenant-unsigned",
        }
        status = client.get(status_path, headers=status_headers)
        assert status.status_code == 200
        assert status.json()["artifact"]["key"].startswith("tenant-signed/")


def test_internal_auth_rejects_tampered_expired_and_replayed_requests():
    body = json.dumps(
        {
            "trace_id": "auth-test",
            "source_system": "unit-test",
            "events": [
                {
                    "event_id": "auth-event",
                    "timestamp": "2026-01-01T00:00:00Z",
                    "actor": "agent",
                    "action": "tool.call",
                }
            ],
        },
        separators=(",", ":"),
    ).encode("utf-8")
    with _client() as client:
        tampered_headers = _request_headers(body, "tenant-a", "nonce-tampered-0001")
        tampered = client.post("/api/v1/traces", content=body + b" ", headers=tampered_headers)
        assert tampered.status_code == 401

        stale_time = int(time.time()) - 120
        expired_headers = _request_headers(body, "tenant-a", "nonce-expired-000001", stale_time)
        expired = client.post("/api/v1/traces", content=body, headers=expired_headers)
        assert expired.status_code == 401
        assert expired.json()["code"] == "internal-auth-expired"

        replay_headers = _request_headers(body, "tenant-a", "nonce-replay-00000001")
        first = client.post("/api/v1/traces", content=body, headers=replay_headers)
        replay = client.post("/api/v1/traces", content=body, headers=replay_headers)
        assert first.status_code == 201
        assert replay.status_code == 401
        assert replay.json()["code"] == "internal-auth-replay"


def test_internal_signature_covers_query_string():
    timestamp = str(int(time.time()))
    nonce = "nonce-query-target-0001"
    signed_target = "/api/v1/submissions/missing"
    headers = {
        "X-Tracewarden-Tenant": "tenant-a",
        "X-Tracewarden-Timestamp": timestamp,
        "X-Tracewarden-Nonce": nonce,
        "X-Tracewarden-Signature": request_signature(
            SECRET,
            method="GET",
            path=signed_target,
            tenant_id="tenant-a",
            timestamp=timestamp,
            nonce=nonce,
            body=b"",
        ),
    }

    with _client() as client:
        response = client.get(
            "/api/v1/submissions/missing?tenant=beta", headers=headers
        )

    assert response.status_code == 401


def test_non_loopback_requires_long_secret_and_redis_replay_store():
    with pytest.raises(ValidationError):
        Settings(host="0.0.0.0")
    with pytest.raises(ValidationError):
        Settings(host="0.0.0.0", internal_auth_secret=SECRET)

    settings = Settings(
        host="0.0.0.0",
        internal_auth_secret=SECRET,
        redis_url="redis://redis:6379/0",
    )
    assert settings.host == "0.0.0.0"


def test_cli_host_override_cannot_bypass_non_loopback_validation():
    settings = Settings(storage_backend="memory")

    with pytest.raises(ValueError, match="INTERNAL_AUTH_SECRET"):
        settings.validate_bind_host("0.0.0.0")


def test_non_loopback_cannot_disable_rate_limiting():
    with pytest.raises(ValidationError, match="RATE_LIMIT_PER_MINUTE must be positive"):
        Settings(
            host="0.0.0.0",
            internal_auth_secret=SECRET,
            redis_url="redis://redis:6379/0",
            rate_limit_per_minute=0,
        )