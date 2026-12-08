"""HMAC request authentication and replay protection."""

from __future__ import annotations

import pytest

from tracewarden_miner.auth import (
    HEADER_HOTKEY,
    HEADER_NONCE,
    HEADER_SIGNATURE,
    HEADER_TIMESTAMP,
    NonceStore,
    RequestAuthenticator,
    sign_request,
)

SECRET = b"0123456789abcdef0123456789abcdef"
HOTKEY = "5ValidatorHotkey"
BODY = b'{"challenge_id":"c1"}'
NOW = 1_800_000_000.0


def _headers(ts: float, nonce: str, signature: str) -> dict[str, str]:
    return {
        HEADER_HOTKEY: HOTKEY,
        HEADER_TIMESTAMP: str(int(ts)),
        HEADER_NONCE: nonce,
        HEADER_SIGNATURE: signature,
    }


def _signed(ts: float, nonce: str, body: bytes = BODY, secret: bytes = SECRET,
            path: str = "/v1/challenge", method: str = "POST") -> dict[str, str]:
    sig = sign_request(secret, method, path, str(int(ts)), nonce, body)
    return _headers(ts, nonce, sig)


def _auth() -> RequestAuthenticator:
    return RequestAuthenticator({HOTKEY: SECRET}, clock=lambda: NOW)


def test_valid_signature_authenticates():
    auth = _auth()
    hotkey = auth.authenticate(_signed(NOW, "nonce-0000000001"), "POST", "/v1/challenge", BODY)
    assert hotkey == HOTKEY


def test_replayed_nonce_rejected():
    auth = _auth()
    headers = _signed(NOW, "nonce-0000000001")
    auth.authenticate(headers, "POST", "/v1/challenge", BODY)
    with pytest.raises(Exception, match="replay"):
        auth.authenticate(headers, "POST", "/v1/challenge", BODY)


def test_tampered_body_rejected():
    auth = _auth()
    headers = _signed(NOW, "nonce-0000000001")
    with pytest.raises(Exception, match="signature"):
        auth.authenticate(headers, "POST", "/v1/challenge", BODY + b" ")


def test_path_is_bound_into_signature():
    auth = _auth()
    headers = _signed(NOW, "nonce-0000000001")
    with pytest.raises(Exception, match="signature"):
        auth.authenticate(headers, "POST", "/v1/other", BODY)


def test_stale_timestamp_rejected():
    auth = _auth()
    headers = _signed(NOW - 120, "nonce-0000000001")
    with pytest.raises(Exception, match="skew"):
        auth.authenticate(headers, "POST", "/v1/challenge", BODY)


def test_unknown_hotkey_rejected():
    auth = _auth()
    headers = _signed(NOW, "nonce-0000000001")
    headers[HEADER_HOTKEY] = "unknown-hotkey"
    with pytest.raises(Exception, match="unknown"):
        auth.authenticate(headers, "POST", "/v1/challenge", BODY)


def test_short_nonce_rejected():
    auth = _auth()
    headers = _signed(NOW, "short")
    with pytest.raises(Exception, match="nonce"):
        auth.authenticate(headers, "POST", "/v1/challenge", BODY)


def test_failed_signature_does_not_burn_nonce():
    auth = _auth()
    bad = _signed(NOW, "nonce-0000000001", secret=b"wrong-secret-wrong-secret-wrong!")
    with pytest.raises(Exception):
        auth.authenticate(bad, "POST", "/v1/challenge", BODY)
    # The same nonce is still usable with a correct signature.
    auth.authenticate(_signed(NOW, "nonce-0000000001"), "POST", "/v1/challenge", BODY)


def test_nonce_store_expires_entries():
    now = [0.0]
    store = NonceStore(ttl_seconds=10, clock=lambda: now[0])
    assert store.check_and_store("abc")
    assert not store.check_and_store("abc")
    now[0] = 11.0
    assert store.check_and_store("abc")  # expired, accepted again
    assert len(store) == 1
