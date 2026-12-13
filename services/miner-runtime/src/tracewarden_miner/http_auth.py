"""Bittensor http_auth verification for subnet validators (v11 model).

Miners no longer serve axon synapses; they publish an HTTP endpoint via
the ServeAxon intent and authenticate callers with signed HTTP requests
(``bittensor.http_auth``). This module verifies those signatures when the
``bittensor`` package is available; the shared-secret HMAC path remains
for local/private validator-miner pairs.

Env:
    TW_MINER_HOTKEY_SS58            this miner's hotkey (receiver identity)
    TW_MINER_ALLOWED_VALIDATORS     comma-separated validator ss58 allowlist
                                    (empty = any correctly-signed caller)
"""

from __future__ import annotations

import os
import threading


class HttpAuthUnavailable(Exception):
    """bittensor package not installed; http_auth cannot be verified."""


class HttpAuthRejected(Exception):
    """http_auth headers present but verification failed."""


_nonce_store = None
_nonce_lock = threading.Lock()


def _store():
    global _nonce_store
    if _nonce_store is None:
        with _nonce_lock:
            if _nonce_store is None:
                from bittensor.http_auth import InMemoryNonceStore

                _nonce_store = InMemoryNonceStore()
    return _nonce_store


def looks_like_http_auth(headers) -> bool:
    return any(str(k).lower().startswith("x-bittensor") for k in headers.keys())


def verify_http_auth(headers, method: str, path: str, body: bytes) -> str:
    """Verify a signed request; return caller hotkey ss58.

    Raises HttpAuthUnavailable if bittensor is not installed,
    HttpAuthRejected if verification or the allowlist check fails.
    """
    try:
        from bittensor import http_auth
    except Exception as exc:  # pragma: no cover - depends on deployment extras
        raise HttpAuthUnavailable(str(exc)) from exc

    receiver = os.environ.get("TW_MINER_HOTKEY_SS58", "").strip()
    # Trusted-configuration pin for the sender signature scheme (docs:
    # supply expected_crypto_type from trusted config). Default 1 = sr25519,
    # the legacy hotkey scheme; override for ed25519/PQ hotkey fleets.
    try:
        expected_crypto_type = int(os.environ.get("TW_MINER_EXPECTED_CRYPTO_TYPE", "1"))
    except ValueError as exc:
        raise HttpAuthRejected(f"invalid TW_MINER_EXPECTED_CRYPTO_TYPE: {exc}") from exc
    try:
        caller = http_auth.verify(
            headers,
            body,
            method=method,
            path=path,
            self_hotkey_ss58=receiver,
            expected_crypto_type=expected_crypto_type,
            require_receiver=bool(receiver),
            nonce_store=_store(),
        )
    except Exception as exc:
        raise HttpAuthRejected(str(exc)) from exc

    allowed = {
        s.strip()
        for s in os.environ.get("TW_MINER_ALLOWED_VALIDATORS", "").split(",")
        if s.strip()
    }
    if allowed and caller.hotkey_ss58 not in allowed:
        raise HttpAuthRejected("caller hotkey not allowlisted")
    return caller.hotkey_ss58
