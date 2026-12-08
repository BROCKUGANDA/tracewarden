"""Structured error hierarchy for the TRACEWARDEN Python SDK.

Every failure is a :class:`TracewardenError` subclass so callers can
distinguish transport failures, HTTP status classes and schema drift
without string-matching messages.
"""

from __future__ import annotations


class TracewardenError(Exception):
    """Base class for every error raised by this SDK."""


class TracewardenNetworkError(TracewardenError):
    """The request never produced an HTTP response (connection, DNS, reset)."""


class TracewardenTimeoutError(TracewardenNetworkError):
    """The request exceeded the configured deadline."""


class TracewardenValidationError(TracewardenError):
    """The server answered with a payload that failed schema validation."""

    def __init__(self, message: str, issues: list[str]) -> None:
        super().__init__(message)
        self.issues = issues


class TracewardenApiError(TracewardenError):
    """Non-2xx HTTP response."""

    def __init__(
        self,
        message: str,
        *,
        status: int,
        body: str,
        code: str | None = None,
        request_id: str | None = None,
        retry_after_ms: float | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.body = body
        self.code = code
        self.request_id = request_id
        self.retry_after_ms = retry_after_ms


class TracewardenAuthError(TracewardenApiError):
    """401/403: credentials missing, invalid or lacking permission."""


class TracewardenNotFoundError(TracewardenApiError):
    """404: the addressed resource does not exist."""


class TracewardenUnavailableError(TracewardenApiError):
    """429 or a 5xx that survived every retry."""


def error_for_status(
    status: int,
    message: str,
    *,
    body: str,
    code: str | None = None,
    request_id: str | None = None,
    retry_after_ms: float | None = None,
) -> TracewardenApiError:
    """Pick the most specific error class for an HTTP status code."""
    kwargs = {
        "status": status,
        "body": body,
        "code": code,
        "request_id": request_id,
        "retry_after_ms": retry_after_ms,
    }
    if status in (401, 403):
        return TracewardenAuthError(message, **kwargs)
    if status == 404:
        return TracewardenNotFoundError(message, **kwargs)
    if status == 429 or status >= 500:
        return TracewardenUnavailableError(message, **kwargs)
    return TracewardenApiError(message, **kwargs)
