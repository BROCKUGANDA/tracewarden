"""Shared signing primitives for private TRACEWARDEN service requests."""

from __future__ import annotations

import hashlib
import hmac


def request_signature(
    secret: str,
    *,
    method: str,
    path: str,
    tenant_id: str,
    timestamp: str,
    nonce: str,
    body: bytes,
) -> str:
    body_digest = hashlib.sha256(body).hexdigest()
    canonical = "\n".join(
        (
            "tracewarden-internal-request-v1",
            method.upper(),
            path,
            tenant_id,
            timestamp,
            nonce,
            body_digest,
        )
    ).encode("utf-8")
    return hmac.new(secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


def response_signature(secret: str, *, nonce: str, status_code: int, body: bytes) -> str:
    body_digest = hashlib.sha256(body).hexdigest()
    canonical = "\n".join(
        ("tracewarden-internal-response-v1", nonce, str(status_code), body_digest)
    ).encode("utf-8")
    return hmac.new(secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()