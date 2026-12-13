"""FastAPI application factory for the trace ingestion service."""

from __future__ import annotations

import asyncio
import contextlib
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

from fastapi import FastAPI, Header, Query, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse

from ..codes import CATALOG, IngestionErrorCode, IngestionFailure
from ..config import Settings
from ..internal_auth import (
    InternalAuthMiddleware,
    MemoryReplayGuard,
    RedisReplayGuard,
    ReplayGuard,
)
from ..jsonio import HardenedJSONError, loads_hardened, to_failure
from ..ratelimit import (
    DisabledRateLimiter,
    RateLimiter,
    RateLimiterUnavailable,
    RedisTokenBucketLimiter,
    TokenBucketLimiter,
)
from ..service import IngestionService
from ..uploads import UploadManager

GZIP_MAGIC = b"\x1f\x8b"

_JSON_TYPES = ("application/json", "text/json", "")


class Metrics:
    """Minimal in-process Prometheus-style counters."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[tuple[str, tuple[tuple[str, str], ...]], int] = {}

    def inc(self, name: str, **labels: str) -> None:
        key = (name, tuple(sorted(labels.items())))
        with self._lock:
            self._counters[key] = self._counters.get(key, 0) + 1

    def render(self) -> str:
        lines: list[str] = []
        with self._lock:
            items = sorted(self._counters.items())
        for (name, labels), value in items:
            label_text = ",".join(f'{k}="{v}"' for k, v in labels)
            lines.append(f"{name}{{{label_text}}} {value}" if label_text else f"{name} {value}")
        return "\n".join(lines) + "\n"


def _read_body(request: Request, max_bytes: int) -> bytes:
    """Streaming read with a hard byte cap (Content-Length is only advisory)."""
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            if int(declared) > max_bytes:
                raise IngestionFailure(
                    IngestionErrorCode.PAYLOAD_TOO_LARGE,
                    f"Content-Length {declared} exceeds limit {max_bytes}",
                )
        except ValueError:
            pass
    return b""  # replaced by streaming version below


async def _stream_body(request: Request, max_bytes: int) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            if int(declared) > max_bytes:
                raise IngestionFailure(
                    IngestionErrorCode.PAYLOAD_TOO_LARGE,
                    f"Content-Length {declared} exceeds limit {max_bytes}",
                )
        except ValueError:
            pass
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > max_bytes:
            raise IngestionFailure(
                IngestionErrorCode.PAYLOAD_TOO_LARGE,
                f"body exceeds limit {max_bytes} bytes (read {total})",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _decompress(body: bytes, encoding: str, *, max_output_bytes: int) -> bytes:
    import zlib

    encoding = (encoding or "").lower().strip()
    if encoding in ("", "identity"):
        if len(body) > max_output_bytes:
            raise IngestionFailure(
                IngestionErrorCode.PAYLOAD_TOO_LARGE,
                f"body exceeds limit {max_output_bytes} bytes",
            )
        return body
    if encoding == "gzip":
        decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    elif encoding == "deflate":
        decoder = zlib.decompressobj()
    else:
        raise IngestionFailure(
            IngestionErrorCode.UNSUPPORTED_CONTENT_ENCODING,
            f"Content-Encoding {encoding!r} is not supported (use gzip or deflate)",
        )

    output: list[bytes] = []
    total = 0
    try:
        for offset in range(0, len(body), 64 * 1024):
            pending = body[offset:offset + 64 * 1024]
            while pending:
                part = decoder.decompress(pending, max_output_bytes - total + 1)
                total += len(part)
                if total > max_output_bytes:
                    raise IngestionFailure(
                        IngestionErrorCode.PAYLOAD_TOO_LARGE,
                        f"decompressed body exceeds limit {max_output_bytes} bytes",
                    )
                if part:
                    output.append(part)
                remaining = decoder.unconsumed_tail
                if remaining == pending and not part:
                    raise IngestionFailure(
                        IngestionErrorCode.INVALID_JSON, "compressed body could not be decoded"
                    )
                pending = remaining
        tail = decoder.flush(max_output_bytes - total + 1)
    except zlib.error as exc:
        raise IngestionFailure(
            IngestionErrorCode.INVALID_JSON, "compressed body is invalid"
        ) from exc
    total += len(tail)
    if total > max_output_bytes:
        raise IngestionFailure(
            IngestionErrorCode.PAYLOAD_TOO_LARGE,
            f"decompressed body exceeds limit {max_output_bytes} bytes",
        )
    if tail:
        output.append(tail)
    if not decoder.eof or decoder.unused_data:
        raise IngestionFailure(
            IngestionErrorCode.INVALID_JSON, "compressed body is incomplete or has trailing data"
        )
    return b"".join(output)


def _problem(failure: IngestionFailure) -> JSONResponse:
    return JSONResponse(
        failure.as_problem(),
        status_code=failure.http_status,
        headers={"X-Ingestion-Error-Code": failure.code.value},
    )


def _tenant(header_value: str | None, settings: Settings, request: Request | None = None) -> str:
    trusted_tenant = getattr(request.state, "trusted_tenant_id", None) if request else None
    return trusted_tenant or header_value or settings.default_tenant


def create_app(
    settings: Settings | None = None,
    *,
    service: IngestionService | None = None,
    limiter: RateLimiter | None = None,
    uploads: UploadManager | None = None,
    replay_guard: ReplayGuard | None = None,
) -> FastAPI:
    settings = settings or Settings()
    replay_guard = replay_guard or (
        RedisReplayGuard(settings.redis_url) if settings.redis_url else MemoryReplayGuard()
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        sweeper: asyncio.Task[None] | None = None
        try:
            if isinstance(app.state.replay_guard, RedisReplayGuard):
                await app.state.replay_guard.ping()
            if isinstance(app.state.limiter, RedisTokenBucketLimiter):
                await asyncio.to_thread(app.state.limiter.ping)
            app.state.uploads.sweep_expired()

            async def sweep_uploads() -> None:
                while True:
                    await asyncio.sleep(min(settings.upload_session_ttl_seconds, 60))
                    app.state.uploads.sweep_expired()

            sweeper = asyncio.create_task(sweep_uploads())
            yield
        finally:
            if sweeper is not None:
                sweeper.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await sweeper
            if isinstance(app.state.replay_guard, RedisReplayGuard):
                await app.state.replay_guard.close()
            if isinstance(app.state.limiter, RedisTokenBucketLimiter):
                await asyncio.to_thread(app.state.limiter.close)

    app = FastAPI(
        title="TRACEWARDEN Trace Ingestion",
        version=settings.service_version,
        description=(
            "Normalizes agent execution traces from many source formats into the "
            "canonical TRACEWARDEN event model, with validation, redaction and "
            "quarantine before any external processing."
        ),
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.service = service or IngestionService(settings)
    if limiter is not None:
        app.state.limiter = limiter
    elif settings.rate_limit_per_minute <= 0:
        app.state.limiter = DisabledRateLimiter()
    elif settings.redis_url:
        app.state.limiter = RedisTokenBucketLimiter(
            settings.redis_url,
            settings.rate_limit_per_minute,
            settings.rate_limit_burst,
        )
    else:
        app.state.limiter = TokenBucketLimiter(
            settings.rate_limit_per_minute, settings.rate_limit_burst
        )
    app.state.uploads = uploads or UploadManager(
        app.state.service.storage,
        ttl_seconds=settings.upload_session_ttl_seconds,
        default_max_bytes=settings.effective_upload_max_bytes,
        chunk_limit=settings.upload_chunk_bytes,
    )
    app.state.metrics = Metrics()
    app.state.storage = app.state.service.storage
    app.state.replay_guard = replay_guard

    _install_exception_handlers(app)
    _install_routes(app)
    app.add_middleware(
        InternalAuthMiddleware,
        settings=settings,
        replay_guard=replay_guard,
    )
    return app


class RateLimited(IngestionFailure):
    """Rate-limit rejection carrying the RateLimit-* / Retry-After headers."""

    def __init__(self, failure: IngestionFailure, headers: dict[str, str]):
        super().__init__(failure.code, failure.detail, issues=failure.issues)
        self.headers = headers


def _install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(IngestionFailure)
    async def _ingestion_failure(_: Request, exc: IngestionFailure) -> JSONResponse:
        headers = {"X-Ingestion-Error-Code": exc.code.value}
        headers.update(getattr(exc, "headers", {}))
        return JSONResponse(exc.as_problem(), status_code=exc.http_status, headers=headers)

    @app.exception_handler(RateLimiterUnavailable)
    async def _rate_limiter_unavailable(_: Request, _exc: RateLimiterUnavailable) -> JSONResponse:
        return JSONResponse(
            {
                "type": "about:blank",
                "title": "Service Unavailable",
                "status": 503,
                "code": "rate-limiter-unavailable",
                "detail": "The shared rate limiter is temporarily unavailable.",
            },
            status_code=503,
            headers={"Retry-After": "1"},
        )


def _install_routes(app: FastAPI) -> None:
    settings: Settings = app.state.settings

    def check_rate(request: Request, response: Response | None = None, cost: int = 1) -> None:
        tenant = _tenant(request.headers.get(settings.tenant_header), settings, request)
        decision = app.state.limiter.check(tenant, cost)
        apply_rate_decision(tenant, decision, response)

    async def check_rate_async(
        request: Request, response: Response | None = None, cost: int = 1
    ) -> None:
        tenant = _tenant(request.headers.get(settings.tenant_header), settings, request)
        decision = await asyncio.to_thread(app.state.limiter.check, tenant, cost)
        apply_rate_decision(tenant, decision, response)

    def apply_rate_decision(
        tenant: str, decision: Any, response: Response | None
    ) -> None:
        headers = decision.headers()
        if response is not None:
            for key, value in headers.items():
                response.headers[key] = value
        if not decision.allowed:
            app.state.metrics.inc("tracewarden_ingestion_rate_limited_total")
            raise RateLimited(
                IngestionFailure(
                    IngestionErrorCode.RATE_LIMITED,
                    f"rate limit {decision.limit}/min exceeded for tenant {tenant!r}; "
                    f"retry after {decision.retry_after}s",
                ),
                headers,
            )

    # --- health / metrics ------------------------------------------------
    @app.get("/health", tags=["ops"])
    @app.get("/healthz", include_in_schema=False, tags=["ops"])
    def health() -> dict[str, Any]:
        return {"status": "ok", "service": settings.service_name, "version": settings.service_version}

    @app.get("/ready", tags=["ops"], response_class=JSONResponse)
    async def readiness() -> JSONResponse:
        if isinstance(app.state.replay_guard, RedisReplayGuard):
            try:
                await app.state.replay_guard.ping()
            except Exception:
                return JSONResponse({"status": "not_ready"}, status_code=503)
        return JSONResponse({"status": "ready"})

    @app.get("/metrics", response_class=PlainTextResponse, tags=["ops"])
    def metrics() -> str:
        return app.state.metrics.render()

    # --- adapters --------------------------------------------------------
    @app.get("/api/v1/adapters", tags=["adapters"])
    def list_adapters() -> dict[str, Any]:
        return {"adapters": app.state.service.registry.describe()}

    @app.get("/api/v1/failure-catalog", tags=["reference"])
    def failure_catalog() -> dict[str, Any]:
        return {"failures": [spec.as_dict() for spec in CATALOG.values()]}

    # --- submission ------------------------------------------------------
    @app.post("/api/v1/traces", status_code=201, tags=["traces"])
    async def submit_trace(
        request: Request,
        response: Response,
        x_tenant_id: str | None = Header(default=None),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
        adapter: str | None = Query(default=None),
        trace_id: str | None = Query(default=None),
        schema_version: str | None = Query(default=None),
        data_classification: str | None = Query(default=None),
    ) -> dict[str, Any]:
        await check_rate_async(request, response)
        tenant = _tenant(x_tenant_id, settings, request)
        content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if content_type not in _JSON_TYPES:
            raise IngestionFailure(
                IngestionErrorCode.UNSUPPORTED_MEDIA_TYPE,
                f"Content-Type {content_type!r} is not supported; send application/json",
            )
        body = await _stream_body(request, settings.max_payload_bytes)
        if not body:
            raise IngestionFailure(IngestionErrorCode.EMPTY_BODY, "request body is empty")
        try:
            body = _decompress(
                body,
                request.headers.get("content-encoding", ""),
                max_output_bytes=settings.max_payload_bytes,
            )
        except IngestionFailure:
            raise
        except Exception as exc:  # zlib.error
            raise IngestionFailure(
                IngestionErrorCode.INVALID_JSON,
                f"body could not be decompressed: {exc}",
            ) from exc
        if len(body) > settings.max_payload_bytes:
            raise IngestionFailure(
                IngestionErrorCode.PAYLOAD_TOO_LARGE,
                f"decompressed body exceeds limit {settings.max_payload_bytes}",
            )
        try:
            payload = loads_hardened(
                body,
                max_depth=settings.max_json_depth,
                max_string_length=settings.max_string_length,
            )
        except HardenedJSONError as exc:
            raise to_failure(exc) from exc

        envelope: dict[str, Any] = {}
        adapter_name = adapter or "structured-json"
        if isinstance(payload, dict) and "adapter" in payload and "payload" in payload:
            # Submission envelope form.
            envelope = payload
            raw_adapter = payload.get("adapter")
            adapter_name = raw_adapter if isinstance(raw_adapter, str) else adapter_name
            payload = payload["payload"]
            for key, value in envelope.items():
                if key in {
                    "adapter", "payload", "idempotency_key", "submission_id", "trace_id",
                    "source_system", "schema_version", "data_classification", "submitted_at",
                }:
                    continue
                raise IngestionFailure(
                    IngestionErrorCode.INVALID_ENVELOPE,
                    f"unknown envelope field {key!r}",
                    pointer=f"/{key}",
                )
            trace_id = envelope.get("trace_id", trace_id)
            schema_version = envelope.get("schema_version", schema_version)
            data_classification = envelope.get("data_classification", data_classification)
            idempotency_key = envelope.get("idempotency_key", idempotency_key)
            submission_id = envelope.get("submission_id")
            submitted_at_value = envelope.get("submitted_at")
            if submitted_at_value is None:
                submitted_at = None
            elif isinstance(submitted_at_value, str):
                try:
                    submitted_at = datetime.fromisoformat(
                        submitted_at_value.replace("Z", "+00:00")
                    )
                except ValueError as exc:
                    raise IngestionFailure(
                        IngestionErrorCode.INVALID_ENVELOPE,
                        "submitted_at must be an ISO-8601 timestamp",
                        pointer="/submitted_at",
                    ) from exc
            else:
                raise IngestionFailure(
                    IngestionErrorCode.INVALID_ENVELOPE,
                    "submitted_at must be an ISO-8601 timestamp",
                    pointer="/submitted_at",
                )
            source_system = envelope.get("source_system")
        else:
            submission_id = None
            submitted_at = None
            source_system = None

        record, replayed = app.state.service.submit(
            payload,
            adapter=adapter_name,
            tenant_id=tenant,
            trace_id=trace_id if isinstance(trace_id, str) else None,
            source_system=source_system if isinstance(source_system, str) else None,
            schema_version=schema_version if isinstance(schema_version, str) else None,
            data_classification=(
                data_classification if isinstance(data_classification, str) else None
            ),
            idempotency_key=idempotency_key,
            submission_id=submission_id if isinstance(submission_id, str) else None,
            submitted_at=submitted_at,
        )
        app.state.metrics.inc(
            "tracewarden_ingestion_submissions_total",
            status="replayed" if replayed else record.status,
        )
        response.headers["Idempotent-Replayed"] = "true" if replayed else "false"
        body_out = record.result.status_payload()
        body_out["submission_id"] = record.submission_id
        body_out["replayed"] = replayed
        body_out["normalized_trace"] = record.result.core_trace()
        body_out["normalization"] = {
            "status": record.status,
            "redaction": record.result.artifact["redaction"],
            "quarantine": record.result.quarantine,
            "artifact": {
                "key": record.result.artifact_key,
                "sha256": record.result.artifact_sha256,
                "size": record.result.artifact_size,
            },
        }
        return body_out

    # --- status ----------------------------------------------------------
    @app.get("/api/v1/traces/{trace_id}", tags=["traces"])
    def get_trace_status(
        trace_id: str, request: Request, response: Response,
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, Any]:
        check_rate(request, response)
        tenant = _tenant(x_tenant_id, settings, request)
        record = app.state.service.get_by_trace(tenant, trace_id)
        if record is None:
            raise IngestionFailure(
                IngestionErrorCode.UPLOAD_NOT_FOUND, f"trace {trace_id!r} not found"
            )
        out = record.result.status_payload()
        out["submission_id"] = record.submission_id
        out["tenant_id"] = record.tenant_id
        return out

    @app.get("/api/v1/submissions/{submission_id}", tags=["traces"])
    def get_submission(
        submission_id: str,
        request: Request,
        response: Response,
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, Any]:
        check_rate(request, response)
        tenant = _tenant(x_tenant_id, settings, request)
        record = app.state.service.get_submission(tenant, submission_id)
        if record is None:
            raise IngestionFailure(
                IngestionErrorCode.UPLOAD_NOT_FOUND, f"submission {submission_id!r} not found"
            )
        return {**record.summary(), "result": record.result.status_payload()}

    # --- resumable uploads ----------------------------------------------
    @app.post("/api/v1/uploads", status_code=201, tags=["uploads"])
    def create_upload(
        request: Request, response: Response,
        total_bytes: int | None = Query(default=None),
        sha256: str | None = Query(default=None),
        adapter: str | None = Query(default=None),
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, Any]:
        check_rate(request, response)
        tenant = _tenant(x_tenant_id, settings, request)
        session = app.state.uploads.create(
            tenant, total_bytes=total_bytes, sha256=sha256, adapter=adapter
        )
        return {
            "upload_id": session.upload_id,
            "offset": 0,
            "total_bytes": session.total_bytes,
            "expires_at": session.expires_at,
            "chunk_limit": settings.upload_chunk_bytes,
        }

    @app.get("/api/v1/uploads/{upload_id}", tags=["uploads"])
    def get_upload(
        upload_id: str,
        request: Request,
        response: Response,
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, Any]:
        check_rate(request, response)
        tenant = _tenant(x_tenant_id, settings, request)
        return app.state.uploads.describe(
            app.state.uploads.get(upload_id, tenant_id=tenant)
        )

    @app.put("/api/v1/uploads/{upload_id}", tags=["uploads"])
    async def append_upload(
        upload_id: str, request: Request, response: Response,
        content_range: str | None = Header(default=None, alias="Content-Range"),
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, Any]:
        await check_rate_async(request, response)
        tenant = _tenant(x_tenant_id, settings, request)
        app.state.uploads.get(upload_id, tenant_id=tenant)
        offset: int | None = None
        range_end: int | None = None
        range_total: int | None = None
        if content_range:
            # Content-Range: bytes <start>-<end>/<total|*>
            try:
                unit, rest = content_range.split(" ", 1)
                span, total = rest.split("/", 1)
                start, end = span.split("-", 1)
                if unit != "bytes":
                    raise ValueError("unsupported range unit")
                offset = int(start)
                range_end = int(end)
                range_total = None if total == "*" else int(total)
                if offset < 0 or range_end < offset or (range_total is not None and range_total <= range_end):
                    raise ValueError("invalid byte range")
            except ValueError as exc:
                raise IngestionFailure(
                    IngestionErrorCode.INVALID_ENVELOPE,
                    f"bad Content-Range {content_range!r}; expected 'bytes <start>-<end>/<total|*>'",
                ) from exc
        data = await _stream_body(request, settings.upload_chunk_bytes)
        try:
            data = _decompress(
                data,
                request.headers.get("content-encoding", ""),
                max_output_bytes=settings.upload_chunk_bytes,
            )
        except IngestionFailure:
            raise
        if range_end is not None and offset is not None and range_end - offset + 1 != len(data):
            raise IngestionFailure(
                IngestionErrorCode.INVALID_ENVELOPE,
                "Content-Range length does not match the decoded chunk size",
            )
        session = app.state.uploads.get(upload_id, tenant_id=tenant)
        if range_total is not None and session.total_bytes not in (None, range_total):
            raise IngestionFailure(
                IngestionErrorCode.INVALID_ENVELOPE,
                "Content-Range total does not match the upload declaration",
            )
        session = app.state.uploads.append(upload_id, data, tenant_id=tenant, offset=offset)
        return {"upload_id": session.upload_id, "offset": session.offset}

    @app.post("/api/v1/uploads/{upload_id}/complete", status_code=201, tags=["uploads"])
    def complete_upload(
        upload_id: str,
        request: Request,
        response: Response,
        adapter: str | None = Query(default=None),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, Any]:
        check_rate(request, response)
        tenant = _tenant(x_tenant_id, settings, request)
        payload_bytes, session = app.state.uploads.complete(upload_id, tenant_id=tenant)
        try:
            payload = loads_hardened(
                payload_bytes,
                max_depth=settings.max_json_depth,
                max_string_length=settings.max_string_length,
            )
        except HardenedJSONError as exc:
            app.state.uploads.abort(upload_id, tenant_id=tenant)
            raise to_failure(exc) from exc
        try:
            record, replayed = app.state.service.submit(
                payload,
                adapter=adapter or session.adapter or "structured-json",
                tenant_id=tenant,
                idempotency_key=idempotency_key,
            )
        finally:
            app.state.uploads.abort(upload_id, tenant_id=tenant)  # staging chunks are always cleaned up
        out = record.result.status_payload()
        out["submission_id"] = record.submission_id
        out["replayed"] = replayed
        return out

    @app.delete("/api/v1/uploads/{upload_id}", tags=["uploads"])
    def abort_upload(
        upload_id: str,
        request: Request,
        response: Response,
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, bool]:
        check_rate(request, response)
        tenant = _tenant(x_tenant_id, settings, request)
        aborted = app.state.uploads.abort(upload_id, tenant_id=tenant)
        if not aborted:
            raise IngestionFailure(
                IngestionErrorCode.UPLOAD_NOT_FOUND, f"upload {upload_id!r} not found"
            )
        return {"aborted": True}

    # --- OpenAPI convenience -------------------------------------------
    @app.get("/api/v1/openapi.json", include_in_schema=False)
    def openapi_alias() -> JSONResponse:
        return JSONResponse(app.openapi())
