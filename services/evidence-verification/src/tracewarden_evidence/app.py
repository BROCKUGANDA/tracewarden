"""FastAPI application for the evidence verification service.

Thin authenticated wrapper over the canonical core verifier: verdicts are
computed by ``VerificationEngine`` (which delegates status/score to
``tracewarden_core.evidence``). Mutating-free but still authenticated:
``POST /api/v1/verify`` and ``GET /api/v1/checks`` require the internal
HMAC headers used by the API-to-ingestion gateway
(``X-Tracewarden-Tenant/Timestamp/Nonce/Signature`` over
``tracewarden_core.internal_auth.request_signature``) with secret from
``TRACEWARDEN_EVIDENCE_SHARED_SECRET``. ``GET /health`` stays public.
The CLI (``verify|checks`` over local files) needs no secret.
"""

from __future__ import annotations

import hmac
import os
import re
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from tracewarden_core.internal_auth import request_signature

from tracewarden_evidence.engine import VerificationEngine
from tracewarden_evidence.schemas import VerifyRequest, VerifyResponse
from tracewarden_evidence.verdicts import CHECKS_VERSION, VERIFICATION_SCHEMA_VERSION

_SIGNATURE_PATTERN = re.compile(r"^[a-f0-9]{64}$")
_NONCE_PATTERN = re.compile(r"^[A-Za-z0-9._~-]{16,128}$")


def _problem(status: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"code": code, "title": code, "status": status, "detail": detail},
    )


class _NonceGuard:
    """Bounded in-process replay guard (single-instance service)."""

    def __init__(self, max_entries: int = 100_000) -> None:
        self._seen: dict[str, float] = {}
        self._max = max_entries

    def claim(self, nonce: str, now: float, window: float) -> bool:
        stale = [k for k, ts in self._seen.items() if now - ts > window]
        for k in stale:
            del self._seen[k]
        if nonce in self._seen:
            return False
        if len(self._seen) >= self._max:
            return False
        self._seen[nonce] = now
        return True


def create_app(
    engine: VerificationEngine | None = None,
    *,
    shared_secret: str | None = None,
    replay_window_seconds: float = 300.0,
) -> FastAPI:
    engine = engine or VerificationEngine()
    secret = shared_secret if shared_secret is not None else os.environ.get(
        "TRACEWARDEN_EVIDENCE_SHARED_SECRET", ""
    )
    guard = _NonceGuard()
    app = FastAPI(
        title="TRACEWARDEN Evidence Verification",
        version="0.1.0",
        description=(
            "Versioned, multi-check verification of miner findings against a trace. "
            f"verification_schema_version={VERIFICATION_SCHEMA_VERSION}, checks_version={CHECKS_VERSION}."
        ),
    )

    async def _authorize(request: Request) -> JSONResponse | None:
        if not secret:
            return _problem(401, "unauthorized", "Evidence service authentication is not configured.")
        tenant = request.headers.get("x-tracewarden-tenant", "")
        timestamp = request.headers.get("x-tracewarden-timestamp", "")
        nonce = request.headers.get("x-tracewarden-nonce", "")
        signature = request.headers.get("x-tracewarden-signature", "")
        if not tenant or not timestamp or not _NONCE_PATTERN.match(nonce) or not _SIGNATURE_PATTERN.match(signature):
            return _problem(401, "unauthorized", "Missing or malformed internal auth headers.")
        try:
            ts = float(timestamp)
        except ValueError:
            return _problem(401, "unauthorized", "Malformed timestamp.")
        now = time.time()
        if abs(now - ts) > replay_window_seconds:
            return _problem(401, "unauthorized", "Stale request timestamp.")
        body = await request.body()
        expected = request_signature(
            secret,
            method=request.method,
            path=request.url.path,
            tenant_id=tenant,
            timestamp=timestamp,
            nonce=nonce,
            body=body,
        )
        if not hmac.compare_digest(expected, signature):
            return _problem(401, "unauthorized", "Invalid request signature.")
        if not guard.claim(nonce, now, replay_window_seconds):
            return _problem(401, "unauthorized", "Replayed nonce.")
        return None

    @app.get("/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "verification_schema_version": VERIFICATION_SCHEMA_VERSION,
            "checks_version": CHECKS_VERSION,
        }

    @app.get("/api/v1/checks", tags=["meta"])
    async def list_checks(request: Request) -> object:
        denied = await _authorize(request)
        if denied is not None:
            return denied
        return [
            {"id": c.id, "version": c.version, "description": c.description, "weight": c.weight}
            for c in engine.checks or []
        ]

    @app.post("/api/v1/verify", response_model=VerifyResponse, tags=["verification"])
    async def verify(request: Request) -> object:
        denied = await _authorize(request)
        if denied is not None:
            return denied
        try:
            payload = await request.json()
            parsed = VerifyRequest.model_validate(payload)
        except Exception:
            return _problem(422, "invalid-request", "Request body is not a valid verify payload.")
        verdict = engine.verify_response(
            parsed.trace,
            parsed.response,
            run_id=parsed.run_id,
            model_version=parsed.model_version,
            benchmark_version=parsed.benchmark_version,
        )
        return VerifyResponse(verdict=verdict, checks_run=[c.id for c in engine.checks or []])

    return app


app = create_app()
