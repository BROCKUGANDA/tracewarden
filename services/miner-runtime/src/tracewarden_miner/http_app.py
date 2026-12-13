"""FastAPI surface for a miner node.

Routes:
    GET  /healthz        liveness + analyzer identity (unauthenticated)
    POST /v1/challenge   authenticated, size-limited challenge intake
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from tracewarden_miner.auth import RequestAuthenticator
from tracewarden_miner.errors import AuthError
from tracewarden_miner.http_auth import (
    HttpAuthRejected,
    HttpAuthUnavailable,
    looks_like_http_auth,
    verify_http_auth,
)
from tracewarden_miner.errors import AnalysisCapacityExceeded, MinerError
from tracewarden_miner.limits import ResourceLimits
from tracewarden_miner.service import MinerService

CHALLENGE_PATH = "/v1/challenge"


class _BodyTooLarge(Exception):
    pass


async def _read_limited(request: Request, max_bytes: int) -> bytes:
    """Read the body while enforcing the size limit on actual bytes received."""
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            if int(declared) > max_bytes:
                raise _BodyTooLarge
        except ValueError:
            pass
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > max_bytes:
            raise _BodyTooLarge
        chunks.append(chunk)
    return b"".join(chunks)


def create_app(
    service: MinerService,
    authenticator: RequestAuthenticator,
    *,
    limits: ResourceLimits | None = None,
) -> FastAPI:
    limits = limits or service.limits
    app = FastAPI(title="tracewarden-miner", version="0.1.0")

    @app.exception_handler(MinerError)
    async def _miner_error(_request: Request, exc: MinerError) -> JSONResponse:
        headers = {"Retry-After": "1"} if isinstance(exc, AnalysisCapacityExceeded) else None
        return JSONResponse(exc.to_payload(), status_code=exc.status_code, headers=headers)

    @app.get("/healthz")
    async def healthz() -> dict[str, object]:
        return {
            "status": "ok",
            "miner_hotkey": service.hotkey,
            "analyzer": {"name": service.analyzer.name, "version": service.analyzer.version},
        }

    @app.post(CHALLENGE_PATH)
    async def challenge(request: Request) -> JSONResponse:
        try:
            body = await _read_limited(request, limits.max_body_bytes)
        except _BodyTooLarge:
            return JSONResponse(
                {"error": {"code": "resource_limit_exceeded", "message": "body exceeds limit"}},
                status_code=413,
            )

        # Authentication over raw bytes as received, before any parsing.
        # Dual-auth: bittensor http_auth (subnet validators, hotkey-signed)
        # takes precedence when its headers are present; otherwise the
        # shared-secret HMAC path (local/private validator pairs).
        if looks_like_http_auth(request.headers):
            try:
                verify_http_auth(request.headers, request.method, request.url.path, body)
            except HttpAuthUnavailable as exc:
                return JSONResponse(
                    {"error": {"code": "unauthorized", "message": "http_auth unavailable on this miner"}},
                    status_code=401,
                )
            except HttpAuthRejected as exc:
                return JSONResponse(
                    {"error": {"code": "unauthorized", "message": f"http_auth rejected: {exc}"}},
                    status_code=401,
                )
        else:
            authenticator.authenticate(request.headers, request.method, request.url.path, body)

        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            return JSONResponse(
                {"error": {"code": "invalid_json", "message": "request body is not valid JSON"}},
                status_code=400,
            )
        if not isinstance(payload, dict):
            return JSONResponse(
                {"error": {"code": "invalid_challenge", "message": "challenge must be a JSON object"}},
                status_code=422,
            )

        response = await asyncio.to_thread(service.handle_challenge, payload)
        return JSONResponse(response.model_dump(mode="json"), status_code=200)

    return app


def app_factory(service: MinerService, authenticator: RequestAuthenticator) -> Callable[[], Awaitable[FastAPI]]:
    """For uvicorn's ``--factory`` with pre-built dependencies."""

    async def _factory() -> FastAPI:
        return create_app(service, authenticator)

    return _factory
