from __future__ import annotations

import json

import httpx
import pytest
import threading
from concurrent.futures import ThreadPoolExecutor

from tracewarden_api.config import Settings
from tracewarden_api.problems import ProblemError
from tracewarden_api.services.ingestion_gateway import (
    IdempotencyLockRegistry,
    call_internal_ingestion,
)
from tracewarden_core.internal_auth import request_signature, response_signature

SECRET = "tracewarden-test-ingestion-secret-with-more-than-32-bytes"


def _settings(**overrides):
    values = {
        "trace_ingestion_url": "http://trace-ingestion:8095",
        "trace_ingestion_internal_secret": SECRET,
    }
    values.update(overrides)
    return Settings(**values)


def test_internal_client_signs_request_and_verifies_signed_normalized_response():
    normalized = {
        "normalized_trace": {"trace_id": "adapter-trace", "events": []},
        "normalization": {"status": "accepted", "artifact": {"sha256": "a" * 64}},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.read()
        tenant = request.headers["X-Tracewarden-Tenant"]
        timestamp = request.headers["X-Tracewarden-Timestamp"]
        nonce = request.headers["X-Tracewarden-Nonce"]
        assert tenant == "tenant-a"
        assert request.url.path == "/api/v1/traces"
        assert request.headers["X-Tracewarden-Signature"] == request_signature(
            SECRET,
            method="POST",
            path=request.url.path,
            tenant_id=tenant,
            timestamp=timestamp,
            nonce=nonce,
            body=body,
        )
        response_body = json.dumps(normalized, separators=(",", ":")).encode()
        return httpx.Response(
            201,
            content=response_body,
            headers={
                "X-Tracewarden-Response-Signature": response_signature(
                    SECRET, nonce=nonce, status_code=201, body=response_body
                )
            },
        )

    result = call_internal_ingestion(
        _settings(),
        "tenant-a",
        {"adapter": "structured-json", "payload": {"events": []}},
        transport=httpx.MockTransport(handler),
    )

    assert result == {
        "trace": normalized["normalized_trace"],
        "normalization": normalized["normalization"],
    }


def test_internal_client_rejects_bad_response_signature():
    response_body = json.dumps(
        {"normalized_trace": {}, "normalization": {}}, separators=(",", ":")
    ).encode()

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            201,
            content=response_body,
            headers={"X-Tracewarden-Response-Signature": "0" * 64},
        )

    with pytest.raises(ProblemError) as error:
        call_internal_ingestion(
            _settings(),
            "tenant-a",
            {"adapter": "structured-json", "payload": {}},
            transport=httpx.MockTransport(handler),
        )

    assert error.value.code == "invalid-trace-ingestion-response"
    assert error.value.status_code == 502


def test_internal_client_enforces_response_limit_while_streaming():
    response_body = b"x" * 2048

    def handler(request: httpx.Request) -> httpx.Response:
        nonce = request.headers["X-Tracewarden-Nonce"]
        return httpx.Response(
            201,
            content=response_body,
            headers={
                "X-Tracewarden-Response-Signature": response_signature(
                    SECRET, nonce=nonce, status_code=201, body=response_body
                )
            },
        )

    with pytest.raises(ProblemError) as error:
        call_internal_ingestion(
            _settings(trace_ingestion_max_response_bytes=1024),
            "tenant-a",
            {"adapter": "structured-json", "payload": {}},
            transport=httpx.MockTransport(handler),
        )

    assert error.value.code == "trace-ingestion-response-too-large"
    assert error.value.status_code == 502


def test_internal_client_maps_upstream_timeout_to_gateway_timeout():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("upstream timed out", request=request)

    with pytest.raises(ProblemError) as error:
        call_internal_ingestion(
            _settings(),
            "tenant-a",
            {"adapter": "structured-json", "payload": {}},
            transport=httpx.MockTransport(handler),
        )

    assert error.value.code == "trace-ingestion-timeout"
    assert error.value.status_code == 504


def test_idempotency_lock_registry_serializes_same_key_and_releases_reference():
    registry = IdempotencyLockRegistry()
    first_entered = threading.Event()
    second_attempted = threading.Event()
    second_entered = threading.Event()
    release_first = threading.Event()

    def first_request():
        with registry.hold("tenant-a:key-1"):
            first_entered.set()
            assert release_first.wait(timeout=2)

    def second_request():
        second_attempted.set()
        with registry.hold("tenant-a:key-1"):
            second_entered.set()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(first_request)
        assert first_entered.wait(timeout=1)
        second = pool.submit(second_request)
        assert second_attempted.wait(timeout=1)
        assert not second_entered.wait(timeout=0.1)
        release_first.set()
        first.result(timeout=2)
        second.result(timeout=2)

    assert second_entered.is_set()
    assert registry._locks == {}