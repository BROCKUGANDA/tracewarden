"""API credential hashing and verification.

Keys are shown once, at creation. We persist only a SHA-256 hash of the
full key plus an indexed lookup prefix, so a database leak does not
expose usable credentials.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

_KEY_PREFIX = "twk"
_RANDOM_BYTES = 32


def generate_api_key() -> str:
    return f"{_KEY_PREFIX}_{secrets.token_urlsafe(_RANDOM_BYTES)}"


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def key_prefix(key: str, length: int) -> str:
    """The indexed, non-secret lookup portion of a key."""
    return key[: length + len(_KEY_PREFIX) + 1]


def verify_api_key(key: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_api_key(key), stored_hash)
