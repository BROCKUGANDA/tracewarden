"""Signed challenge dispatch over HTTP.

The miner's wire contract (mirrored from the miner runtime):
``POST /v1/challenge`` with ``X-Tracewarden-{Hotkey,Timestamp,Nonce,Signature}``
headers; the signature is HMAC-SHA256 over
``METHOD \\n PATH \\n TIMESTAMP \\n NONCE \\n sha256(body)``.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
from dataclasses import dataclass, field

import httpx

CHALLENGE_PATH = "/v1/challenge"


def sign_request(secret: bytes, method: str, path: str, timestamp: str, nonce: str, body: bytes) -> str:
    canonical = "\n".join([method.upper(), path, timestamp, nonce, hashlib.sha256(body).hexdigest()])
    return hmac.new(secret, canonical.encode("utf-8"), hashlib.sha256).hexdigest()


def auth_headers(secret: bytes, hotkey: str, nonce: str, body: bytes, *, now: float | None = None) -> dict[str, str]:
    ts = str(int(now if now is not None else time.time()))
    return {
        "X-Tracewarden-Hotkey": hotkey,
        "X-Tracewarden-Timestamp": ts,
        "X-Tracewarden-Nonce": nonce,
        "X-Tracewarden-Signature": sign_request(secret, "POST", CHALLENGE_PATH, ts, nonce, body),
        "Content-Type": "application/json",
    }


@dataclass(frozen=True)
class DispatchTarget:
    hotkey: str
    base_url: str
    secret: bytes | None = None


@dataclass
class DispatchOutcome:
    """Raw result of one dispatch; parsing is the evaluator's job."""

    hotkey: str
    ok: bool
    latency_ms: int
    body: bytes | None = None
    error: str | None = None
    status_code: int | None = None


@dataclass
class ChallengeDispatcher:
    """Bounded-concurrency HTTP dispatcher.

    An optional ``transport`` lets tests inject a fake transport fleet.
    """

    timeout_s: float = 10.0
    max_concurrency: int = 8
    transport: httpx.AsyncBaseTransport | None = field(default=None)
    #: Identity presented in X-Tracewarden-Hotkey. The wire contract is the
    #: *validator's* hotkey (the miner keys its secret registry by it); empty
    #: falls back to the target hotkey for legacy local/test wiring.
    signer_hotkey: str = ""
    #: Optional bittensor http_auth signer: called as
    #: signer(method=, path=, body=, receiver_ss58=) -> headers dict.
    #: Used for public miners with no shared secret (subnet validators).
    http_auth_signer: object | None = None

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=self.timeout_s,
            transport=self.transport,
            limits=httpx.Limits(max_connections=self.max_concurrency),
        )

    async def dispatch_one(
        self,
        client: httpx.AsyncClient,
        target: DispatchTarget,
        payload: dict[str, object],
        nonce: str,
        max_response_bytes: int = 2_000_000,
    ) -> DispatchOutcome:
        body = json.dumps(payload, separators=(",", ":")).encode()
        headers: dict[str, str] = {}
        if target.secret:
            headers.update(
                auth_headers(target.secret, self.signer_hotkey or target.hotkey, nonce, body)
            )
        if self.http_auth_signer is not None:
            headers.update(
                self.http_auth_signer(  # type: ignore[operator]
                    method="POST",
                    path=CHALLENGE_PATH,
                    body=body,
                    receiver_ss58=target.hotkey,
                )
            )
        if not headers:
            return DispatchOutcome(
                hotkey=target.hotkey,
                ok=False,
                latency_ms=0,
                error="no credentials for target (no shared secret and no http_auth signer configured)",
            )
        started = time.monotonic()
        try:
            async with client.stream(
                "POST", target.base_url.rstrip("/") + CHALLENGE_PATH, content=body, headers=headers
            ) as response:
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > max_response_bytes:
                        return DispatchOutcome(
                            hotkey=target.hotkey,
                            ok=False,
                            latency_ms=int((time.monotonic() - started) * 1000),
                            error=f"response body exceeds limit ({max_response_bytes} bytes)",
                            status_code=response.status_code,
                        )
                    chunks.append(chunk)
                response_content = b"".join(chunks)
        except httpx.TimeoutException:
            return DispatchOutcome(
                hotkey=target.hotkey,
                ok=False,
                latency_ms=int((time.monotonic() - started) * 1000),
                error="timeout",
            )
        except httpx.HTTPError as exc:
            return DispatchOutcome(
                hotkey=target.hotkey,
                ok=False,
                latency_ms=int((time.monotonic() - started) * 1000),
                error=f"transport: {exc.__class__.__name__}",
            )
        latency = int((time.monotonic() - started) * 1000)
        if response.status_code != 200:
            return DispatchOutcome(
                hotkey=target.hotkey,
                ok=False,
                latency_ms=latency,
                body=response_content,
                error=f"http {response.status_code}",
                status_code=response.status_code,
            )
        return DispatchOutcome(
            hotkey=target.hotkey, ok=True, latency_ms=latency, body=response_content, status_code=200
        )

    async def dispatch(
        self,
        targets: list[DispatchTarget],
        payload: dict[str, object],
        nonce: str,
        *,
        max_response_bytes: int = 2_000_000,
    ) -> list[DispatchOutcome]:
        """Dispatch to all targets with bounded concurrency; order follows targets."""
        semaphore = asyncio.Semaphore(self.max_concurrency)
        outcomes: dict[str, DispatchOutcome] = {}

        async def _one(client: httpx.AsyncClient, target: DispatchTarget) -> None:
            async with semaphore:
                outcome = await self.dispatch_one(
                    client, target, payload, nonce, max_response_bytes=max_response_bytes
                )
                outcomes[target.hotkey] = outcome

        async with self._client() as client:
            await asyncio.gather(*(_one(client, t) for t in targets))
        return [outcomes[t.hotkey] for t in targets]
