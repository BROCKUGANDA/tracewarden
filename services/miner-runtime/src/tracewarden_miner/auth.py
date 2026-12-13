"""Request authentication: HMAC-SHA256 signatures over canonical requests
with a TTL nonce store for replay protection.

Wire contract (validator -> miner):

    X-Tracewarden-Hotkey:    requesting validator hotkey (shared secret id)
    X-Tracewarden-Timestamp: unix seconds
    X-Tracewarden-Nonce:     random string, >= 16 chars, single use
    X-Tracewarden-Signature: hex HMAC-SHA256

The signature covers the canonical request::

    METHOD \\n PATH \\n TIMESTAMP \\n NONCE \\n SHA256_HEX(BODY)

with the body bytes exactly as received (the miner verifies against the raw
body, never against re-serialized JSON).
"""

from __future__ import annotations

import hashlib
import hmac
import math
import threading
import time
from collections.abc import Callable, Mapping

from tracewarden_miner.errors import AuthError

HEADER_HOTKEY = "x-tracewarden-hotkey"
HEADER_TIMESTAMP = "x-tracewarden-timestamp"
HEADER_NONCE = "x-tracewarden-nonce"
HEADER_SIGNATURE = "x-tracewarden-signature"

MIN_NONCE_LENGTH = 16


def canonical_request_body(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def build_canonical_request(method: str, path: str, timestamp: str, nonce: str, body: bytes) -> bytes:
    return "\n".join(
        [method.upper(), path, timestamp, nonce, canonical_request_body(body)]
    ).encode("utf-8")


def sign_request(secret: bytes, method: str, path: str, timestamp: str, nonce: str, body: bytes) -> str:
    canonical = build_canonical_request(method, path, timestamp, nonce, body)
    return hmac.new(secret, canonical, hashlib.sha256).hexdigest()


class NonceStore:
    """Single-use nonces with a TTL. Thread-safe; bounded by TTL sweeping.

    A nonce is accepted exactly once within ``ttl_seconds``. Entries older
    than the TTL are swept lazily on each check, so memory is bounded by
    request rate * TTL.
    """

    def __init__(self, ttl_seconds: float, *, clock: Callable[[], float] = time.monotonic) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        self._ttl = ttl_seconds
        self._clock = clock
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    def _sweep(self, now: float) -> None:
        expired = [n for n, seen_at in self._seen.items() if now - seen_at >= self._ttl]
        for n in expired:
            del self._seen[n]

    def check_and_store(self, nonce: str) -> bool:
        """Record ``nonce``; return False if it was already used in the TTL."""
        now = self._clock()
        with self._lock:
            self._sweep(now)
            if nonce in self._seen:
                return False
            self._seen[nonce] = now
            return True

    def __len__(self) -> int:
        with self._lock:
            return len(self._seen)


class RequestAuthenticator:
    """Verifies signed validator requests.

    ``secrets`` maps validator hotkey -> shared secret. Timestamp skew and
    nonce TTL share one window so a captured request cannot be replayed
    after the nonce expires.
    """

    def __init__(
        self,
        secrets: Mapping[str, bytes],
        *,
        max_skew_seconds: float = 60.0,
        nonce_ttl_seconds: float | None = None,
        clock: Callable[[], float] = time.time,
        allow_empty: bool = False,
    ) -> None:
        if not secrets and not allow_empty:
            raise ValueError("at least one validator secret is required")
        self._secrets = dict(secrets)
        self._max_skew = max_skew_seconds
        self._clock = clock
        self._nonces = NonceStore(
            nonce_ttl_seconds if nonce_ttl_seconds is not None else 2 * max_skew_seconds,
            clock=clock,
        )

    @property
    def nonce_store(self) -> NonceStore:
        return self._nonces

    def authenticate(self, headers: Mapping[str, str], method: str, path: str, body: bytes) -> str:
        """Return the authenticated hotkey or raise AuthError."""
        hotkey = headers.get(HEADER_HOTKEY, "")
        timestamp = headers.get(HEADER_TIMESTAMP, "")
        nonce = headers.get(HEADER_NONCE, "")
        signature = headers.get(HEADER_SIGNATURE, "")

        if not (hotkey and timestamp and nonce and signature):
            raise AuthError("missing authentication headers")
        secret = self._secrets.get(hotkey)
        if secret is None:
            raise AuthError("unknown validator hotkey")

        try:
            ts = float(timestamp)
        except ValueError as exc:
            raise AuthError("timestamp is not a number") from exc
        if not math.isfinite(ts):
            raise AuthError("timestamp is not finite")
        if abs(self._clock() - ts) > self._max_skew:
            raise AuthError("timestamp outside allowed skew")

        if len(nonce) < MIN_NONCE_LENGTH:
            raise AuthError("nonce too short")

        expected = sign_request(secret, method, path, timestamp, nonce, body)
        if not hmac.compare_digest(expected, signature.lower()):
            raise AuthError("invalid signature")

        # Only consume the nonce after the signature checks out, so an
        # attacker cannot burn nonces they cannot authenticate.
        if not self._nonces.check_and_store(nonce):
            raise AuthError("nonce already used (replay)")
        return hotkey
