"""Authenticated bounded client for the private trace-ingestion service."""

from __future__ import annotations

import hmac
import hashlib
import json
import secrets
import threading
import time
from contextlib import contextmanager
from typing import Any
from collections.abc import Iterator

import httpx

from tracewarden_api.config import Settings
from tracewarden_api.problems import ProblemError
from tracewarden_core.internal_auth import request_signature, response_signature


class IdempotencyLockRegistry:
    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._locks: dict[str, tuple[threading.Lock, int]] = {}

    @contextmanager
    def hold(self, key: str) -> Iterator[None]:
        with self._guard:
            entry = self._locks.get(key)
            lock, references = entry if entry is not None else (threading.Lock(), 0)
            self._locks[key] = (lock, references + 1)
        acquired = False
        try:
            lock.acquire()
            acquired = True
            yield
        finally:
            if acquired:
                lock.release()
            with self._guard:
                current_lock, references = self._locks[key]
                if references == 1:
                    del self._locks[key]
                else:
                    self._locks[key] = (current_lock, references - 1)


idempotency_locks = IdempotencyLockRegistry()


def adapter_request_fingerprint(envelope: dict[str, Any]) -> str:
    canonical = json.dumps(
        envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def call_internal_ingestion(
    settings: Settings,
    tenant_id: str,
    envelope: dict[str, Any],
    *,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    if not settings.trace_ingestion_url or not settings.trace_ingestion_internal_secret:
        raise ProblemError(
            503,
            "trace-ingestion-unavailable",
            "Service Unavailable",
            detail="Adapter-based trace ingestion is not configured.",
        )

    body = json.dumps(
        envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    nonce = secrets.token_urlsafe(24)
    timestamp = str(int(time.time()))
    path = "/api/v1/traces"
    signature = request_signature(
        settings.trace_ingestion_internal_secret,
        method="POST",
        path=path,
        tenant_id=tenant_id,
        timestamp=timestamp,
        nonce=nonce,
        body=body,
    )
    url = settings.trace_ingestion_url.rstrip("/") + path
    headers = {
        "Content-Type": "application/json",
        "X-Tracewarden-Tenant": tenant_id,
        "X-Tracewarden-Timestamp": timestamp,
        "X-Tracewarden-Nonce": nonce,
        "X-Tracewarden-Signature": signature,
    }

    try:
        with httpx.Client(
            timeout=settings.trace_ingestion_timeout_seconds,
            follow_redirects=False,
            trust_env=False,
            verify=settings.trace_ingestion_ca_bundle or True,
            transport=transport,
        ) as client:
            with client.stream("POST", url, content=body, headers=headers) as response:
                response_body = bytearray()
                for chunk in response.iter_bytes():
                    if len(response_body) + len(chunk) > settings.trace_ingestion_max_response_bytes:
                        raise ProblemError(
                            502,
                            "trace-ingestion-response-too-large",
                            "Bad Gateway",
                            detail="The normalization service response exceeded its limit.",
                        )
                    response_body.extend(chunk)
                raw_response = bytes(response_body)
                response_signature_header = response.headers.get(
                    "X-Tracewarden-Response-Signature", ""
                )
                expected_response_signature = response_signature(
                    settings.trace_ingestion_internal_secret,
                    nonce=nonce,
                    status_code=response.status_code,
                    body=raw_response,
                )
                if not hmac.compare_digest(
                    response_signature_header, expected_response_signature
                ):
                    raise ProblemError(
                        502,
                        "invalid-trace-ingestion-response",
                        "Bad Gateway",
                        detail="The normalization service response could not be authenticated.",
                    )
                status_code = response.status_code
    except httpx.TimeoutException as exc:
        raise ProblemError(
            504,
            "trace-ingestion-timeout",
            "Gateway Timeout",
            detail="The normalization service did not respond before the deadline.",
        ) from exc
    except httpx.HTTPError as exc:
        raise ProblemError(
            503,
            "trace-ingestion-unavailable",
            "Service Unavailable",
            detail="The normalization service is temporarily unavailable.",
        ) from exc

    try:
        document = json.loads(raw_response)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProblemError(
            502,
            "invalid-trace-ingestion-response",
            "Bad Gateway",
            detail="The normalization service returned an invalid response.",
        ) from exc
    if not isinstance(document, dict):
        raise ProblemError(
            502,
            "invalid-trace-ingestion-response",
            "Bad Gateway",
            detail="The normalization service returned an invalid response.",
        )
    if status_code >= 400:
        upstream_code = document.get("code")
        if not isinstance(upstream_code, str):
            upstream_code = "upstream-rejected"
        status = status_code if 400 <= status_code < 500 and status_code not in {401, 403} else 502
        raise ProblemError(
            status,
            "trace-normalization-rejected",
            "Trace normalization failed",
            detail="The normalization service rejected the submitted trace.",
            extra={"upstream_code": upstream_code},
        )

    normalized_trace = document.get("normalized_trace")
    normalization = document.get("normalization")
    if not isinstance(normalized_trace, dict) or not isinstance(normalization, dict):
        raise ProblemError(
            502,
            "invalid-trace-ingestion-response",
            "Bad Gateway",
            detail="The normalization service response is missing required fields.",
        )
    return {"trace": normalized_trace, "normalization": normalization}