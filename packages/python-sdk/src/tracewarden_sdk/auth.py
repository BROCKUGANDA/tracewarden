"""Authentication helpers.

Credentials are never persisted by the SDK. Callers pass a static token, an
API key, or a callable that mints one on demand (rotating keys, signed
sessions, secret-manager lookups).
"""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable
from typing import Protocol

AuthValue = str | None
AuthSource = Callable[[], AuthValue | Awaitable[AuthValue]]


class AuthProvider(Protocol):
    """Return the value for the ``Authorization`` header, or None to omit it."""

    def authorization(self) -> str | None: ...


class BearerAuth:
    """Static ``Bearer <token>`` auth."""

    def __init__(self, token: str) -> None:
        self._token = token

    def authorization(self) -> str:
        return f"Bearer {self._token}"


class ApiKeyAuth:
    """Raw API key sent as the ``Authorization`` header value."""

    def __init__(self, key: str) -> None:
        self._key = key

    def authorization(self) -> str:
        return self._key


class CallableAuth:
    """Wrap a (possibly async) token source.

    The sync client calls ``authorization()``; the async client awaits
    :meth:`authorization_async` so a coroutine-returning source works too.
    """

    def __init__(self, source: AuthSource) -> None:
        self._source = source

    def authorization(self) -> str | None:
        value = self._source()
        if isinstance(value, Awaitable):
            raise TypeError("auth source is async; use the async client")
        return value

    async def authorization_async(self) -> str | None:
        value = self._source()
        if isinstance(value, Awaitable):
            return await value
        return value


def resolve_auth(
    auth: AuthProvider | str | None,
    env: dict[str, str] | None = None,
) -> AuthProvider | None:
    """Normalize ``auth`` or fall back to ``TRACEWARDEN_API_KEY``."""
    if isinstance(auth, str):
        return BearerAuth(auth)
    if auth is not None:
        return auth
    environ = os.environ if env is None else env
    key = environ.get("TRACEWARDEN_API_KEY")
    return BearerAuth(key) if key else None
