"""Signed private requests between the API gateway and ingestion service."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import threading
import time
from typing import Any, Protocol

from tracewarden_core.internal_auth import request_signature, response_signature

from .config import Settings

_TENANT_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_NONCE_PATTERN = re.compile(r"^[A-Za-z0-9._~-]{16,128}$")
_SIGNATURE_PATTERN = re.compile(r"^[a-f0-9]{64}$")


class ReplayGuard(Protocol):
    async def claim(self, key: str, ttl_seconds: int) -> bool: ...


class MemoryReplayGuard:
    """Bounded replay guard for loopback development and deterministic tests."""

    def __init__(self, *, clock=time.time, max_entries: int = 100_000):
        self._clock = clock
        self._max_entries = max_entries
        self._entries: dict[str, float] = {}
        self._lock = threading.Lock()
        self._next_sweep = 0.0

    async def claim(self, key: str, ttl_seconds: int) -> bool:
        now = self._clock()
        with self._lock:
            if now >= self._next_sweep:
                expired = [entry for entry, expires in self._entries.items() if expires <= now]
                for entry in expired:
                    del self._entries[entry]
                self._next_sweep = now + min(ttl_seconds, 60)
            if key in self._entries:
                return False
            if len(self._entries) >= self._max_entries:
                raise RuntimeError("replay guard capacity reached")
            self._entries[key] = now + ttl_seconds
            return True


class RedisReplayGuard:
    """Shared nonce store for ingestion replicas."""

    def __init__(self, redis_url: str):
        from redis.asyncio import Redis

        self._client = Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=1.0,
            socket_timeout=1.0,
        )

    async def claim(self, key: str, ttl_seconds: int) -> bool:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return bool(
            await self._client.set(
                f"tracewarden:ingestion:nonce:{digest}", "1", nx=True, ex=ttl_seconds
            )
        )

    async def ping(self) -> None:
        await self._client.ping()

    async def close(self) -> None:
        await self._client.aclose()


class InternalAuthMiddleware:
    """Authenticate and bound private API requests, then sign JSON responses."""

    def __init__(
        self,
        app: Any,
        *,
        settings: Settings,
        replay_guard: ReplayGuard,
    ):
        self.app = app
        self.settings = settings
        self.replay_guard = replay_guard

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http" or not scope.get("path", "").startswith("/api/v1/"):
            await self.app(scope, receive, send)
            return
        if not self.settings.internal_auth_secret:
            await self.app(scope, receive, send)
            return

        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        body = await self._read_body(receive, send, headers)
        if body is None:
            return

        tenant_id = self._header_text(headers, b"x-tracewarden-tenant")
        timestamp = self._header_text(headers, b"x-tracewarden-timestamp")
        nonce = self._header_text(headers, b"x-tracewarden-nonce")
        signature = self._header_text(headers, b"x-tracewarden-signature")
        if (
            tenant_id is None
            or not _TENANT_PATTERN.fullmatch(tenant_id)
            or timestamp is None
            or nonce is None
            or not _NONCE_PATTERN.fullmatch(nonce)
            or signature is None
            or not _SIGNATURE_PATTERN.fullmatch(signature)
        ):
            await self._reject(send, 401, "internal-auth-required", "Invalid internal request.")
            return

        try:
            request_time = int(timestamp)
        except ValueError:
            await self._reject(send, 401, "internal-auth-required", "Invalid internal request.")
            return
        if abs(int(time.time()) - request_time) > self.settings.internal_auth_max_clock_skew_seconds:
            await self._reject(send, 401, "internal-auth-expired", "Internal request has expired.")
            return

        try:
            request_target = self._request_target(scope)
        except UnicodeDecodeError:
            await self._reject(send, 400, "invalid-request-target", "Invalid request target.")
            return

        expected = request_signature(
            self.settings.internal_auth_secret,
            method=scope.get("method", "GET"),
            path=request_target,
            tenant_id=tenant_id,
            timestamp=timestamp,
            nonce=nonce,
            body=body,
        )
        if not hmac.compare_digest(signature, expected):
            await self._reject(send, 401, "internal-auth-required", "Invalid internal request.")
            return

        try:
            claimed = await self.replay_guard.claim(
                f"{tenant_id}:{nonce}",
                self.settings.internal_auth_max_clock_skew_seconds * 2 + 1,
            )
        except Exception:
            await self._reject(send, 503, "internal-auth-unavailable", "Replay protection is unavailable.")
            return
        if not claimed:
            await self._reject(send, 401, "internal-auth-replay", "Internal request was already used.")
            return

        scope.setdefault("state", {})["trusted_tenant_id"] = tenant_id
        replay = self._replay_body(body)
        await self._send_signed_response(scope, replay, send, nonce)

    async def _read_body(self, receive: Any, send: Any, headers: dict[bytes, bytes]) -> bytes | None:
        length = headers.get(b"content-length")
        if length is not None:
            try:
                if int(length) > self.settings.max_payload_bytes:
                    await self._reject(send, 413, "payload-too-large", "Request body exceeds the limit.")
                    return None
            except ValueError:
                await self._reject(send, 400, "invalid-content-length", "Invalid request length.")
                return None

        chunks: list[bytes] = []
        total = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return None
            if message["type"] != "http.request":
                continue
            chunk = message.get("body", b"")
            total += len(chunk)
            if total > self.settings.max_payload_bytes:
                await self._reject(send, 413, "payload-too-large", "Request body exceeds the limit.")
                return None
            chunks.append(chunk)
            if not message.get("more_body", False):
                return b"".join(chunks)

    async def _send_signed_response(self, scope: dict[str, Any], receive: Any, send: Any, nonce: str) -> None:
        messages: list[dict[str, Any]] = []
        body_parts: list[bytes] = []
        body_size = 0
        status_code = 500

        async def capture(message: dict[str, Any]) -> None:
            nonlocal body_size, status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                messages.append(message)
            elif message["type"] == "http.response.body":
                part = message.get("body", b"")
                body_size += len(part)
                if body_size <= self.settings.max_response_bytes:
                    body_parts.append(part)

        await self.app(scope, receive, capture)
        if body_size > self.settings.max_response_bytes:
            status_code = 502
            body_parts = [json.dumps({"code": "internal-response-too-large"}).encode("utf-8")]
            messages = [{"type": "http.response.start", "status": status_code, "headers": []}]

        response_body = b"".join(body_parts)
        start = next(
            (message for message in messages if message["type"] == "http.response.start"),
            {"type": "http.response.start", "status": status_code, "headers": []},
        )
        response_headers = [
            (key, value)
            for key, value in start.get("headers", [])
            if key.lower() not in {b"x-tracewarden-response-signature", b"content-length"}
        ]
        response_headers.append((b"content-length", str(len(response_body)).encode("ascii")))
        if status_code == 502 and body_size > self.settings.max_response_bytes:
            response_headers.append((b"content-type", b"application/json"))
        signature = response_signature(
            self.settings.internal_auth_secret,
            nonce=nonce,
            status_code=status_code,
            body=response_body,
        )
        response_headers.append((b"x-tracewarden-response-signature", signature.encode("ascii")))
        start["headers"] = response_headers
        await send(start)
        await send({"type": "http.response.body", "body": response_body, "more_body": False})

    @staticmethod
    def _replay_body(body: bytes):
        sent = False

        async def receive() -> dict[str, Any]:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return {"type": "http.disconnect"}

        return receive

    @staticmethod
    def _header_text(headers: dict[bytes, bytes], key: bytes) -> str | None:
        value = headers.get(key)
        if value is None:
            return None
        try:
            return value.decode("ascii")
        except UnicodeDecodeError:
            return None

    @staticmethod
    def _request_target(scope: dict[str, Any]) -> str:
        raw_path = scope.get("raw_path")
        path = raw_path.decode("ascii") if isinstance(raw_path, bytes) else scope.get("path", "/")
        query = scope.get("query_string", b"")
        if query:
            path += "?" + query.decode("ascii")
        return path

    async def _reject(self, send: Any, status: int, code: str, detail: str) -> None:
        body = json.dumps({"code": code, "detail": detail}, separators=(",", ":")).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
            }
        )
        await send({"type": "http.response.body", "body": body, "more_body": False})