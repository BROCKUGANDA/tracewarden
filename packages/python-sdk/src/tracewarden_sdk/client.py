"""The TRACEWARDEN API client: synchronous and asynchronous.

Both clients share the same request pipeline: build headers, attach auth,
enforce a deadline, map transport and HTTP failures onto the structured
errors in :mod:`tracewarden_sdk.errors`, validate the payload with the
pydantic models in :mod:`tracewarden_sdk.models`, and retry transient
failures with exponential backoff.
"""

from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Generic, TypeVar

import httpx
from pydantic import BaseModel, ValidationError
from tracewarden_core.models import Finding, Trace

from tracewarden_sdk.auth import AuthProvider, CallableAuth, resolve_auth
from tracewarden_sdk.errors import (
    TracewardenNetworkError,
    TracewardenTimeoutError,
    TracewardenValidationError,
    error_for_status,
)
from tracewarden_sdk.models import ApiErrorBody, FindingPage, Health, TraceSubmission
from tracewarden_sdk.retry import RetryOptions, backoff_delay, parse_retry_after

M = TypeVar("M", bound=BaseModel)

DEFAULT_TIMEOUT_S = 30.0
DEFAULT_USER_AGENT = "tracewarden-sdk-py/0.1.0"
_UNSET: Any = object()


class _BaseClient(Generic[M]):
    def __init__(
        self,
        base_url: str,
        *,
        auth: AuthProvider | str | None = None,
        timeout: float = DEFAULT_TIMEOUT_S,
        retry: RetryOptions | None = None,
        headers: dict[str, str] | None = None,
        user_agent: str = DEFAULT_USER_AGENT,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._auth = resolve_auth(auth)
        self.timeout = timeout
        self.retry = retry or RetryOptions()
        self._headers = dict(headers or {})
        self.user_agent = user_agent

    # -- shared helpers -------------------------------------------------

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def _headers_for(self, authorization: str | None, has_body: bool) -> dict[str, str]:
        headers = {"accept": "application/json", "user-agent": self.user_agent, **self._headers}
        if authorization is not None:
            headers["authorization"] = authorization
        if has_body:
            headers["content-type"] = "application/json"
        return headers

    def _error_from_response(self, response: httpx.Response, path: str) -> Exception:
        text = response.text
        code = request_id = message = None
        try:
            body = ApiErrorBody.model_validate_json(text)
            code, request_id, message = body.code, body.request_id, body.message
        except ValidationError:
            pass
        detail = message or (text[:500] if text else response.reason_phrase)
        summary = f"{response.status_code} {detail or 'request failed'} ({path})"
        return error_for_status(
            response.status_code,
            summary,
            body=text,
            code=code,
            request_id=request_id,
            retry_after_ms=_retry_after_ms(response),
        )

    def _decode(self, response: httpx.Response, path: str, model: type[M]) -> M:
        if response.status_code >= 400:
            raise self._error_from_response(response, path)
        try:
            payload = json.loads(response.text) if response.text else None
        except json.JSONDecodeError as exc:
            raise TracewardenValidationError(f"response from {path} was not valid JSON", [str(exc)]) from exc
        try:
            return model.model_validate(payload)
        except ValidationError as exc:
            raise TracewardenValidationError(
                f"response from {path} did not match the expected schema",
                [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()],
            ) from exc

    def _should_retry(self, exc: BaseException) -> bool:
        from tracewarden_sdk.errors import TracewardenApiError

        return isinstance(exc, TracewardenApiError) and (
            exc.status in self.retry.retryable_statuses or exc.status >= 500
        )


class TracewardenClient(_BaseClient):
    """Synchronous client. Use as a context manager to reuse connections."""

    def __init__(self, base_url: str, *, transport: httpx.BaseTransport | None = None, **kwargs: Any) -> None:
        super().__init__(base_url, **kwargs)
        self._http = httpx.Client(transport=transport, timeout=self.timeout, follow_redirects=True)

    def __enter__(self) -> TracewardenClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def _request(self, method: str, path: str, model: type[M], *, json_body: Any = _UNSET) -> M:
        auth = self._auth.authorization() if self._auth is not None else None
        has_body = json_body is not _UNSET
        headers = self._headers_for(auth, has_body)
        last: BaseException | None = None
        for attempt in range(1, self.retry.max_attempts + 1):
            try:
                response = self._http.request(
                    method,
                    self._url(path),
                    headers=headers,
                    content=json.dumps(json_body) if has_body else None,
                )
                return self._decode(response, path, model)
            except httpx.TimeoutException as exc:
                last = TracewardenTimeoutError(f"request to {path} timed out after {self.timeout}s")
                last.__cause__ = exc
            except httpx.HTTPError as exc:
                last = TracewardenNetworkError(f"request to {path} failed: {exc}")
                last.__cause__ = exc
            except Exception as exc:  # noqa: BLE001 - re-raised below when not retryable
                if not self._should_retry(exc):
                    raise
                last = exc
            if attempt >= self.retry.max_attempts:
                break
            delay = self._retry_delay(attempt, last)
            time.sleep(delay)
        assert last is not None
        raise last

    def _retry_delay(self, attempt: int, last: BaseException | None) -> float:
        hinted = getattr(last, "retry_after_ms", None)
        if hinted is not None:
            return min(float(hinted) / 1000.0, self.retry.max_delay_s)
        return backoff_delay(attempt, self.retry)

    # -- endpoints ------------------------------------------------------

    def health(self) -> Health:
        return self._request("GET", "/healthz", Health)

    def submit_trace(self, trace: Trace) -> TraceSubmission:
        return self._request("POST", "/v1/traces", TraceSubmission, json_body=trace.model_dump(mode="json"))

    def list_findings(
        self, *, cursor: str | None = None, limit: int | None = None, severity: str | None = None
    ) -> FindingPage:
        params = httpx.QueryParams(
            {k: v for k, v in {"cursor": cursor, "limit": limit, "severity": severity}.items() if v is not None}
        )
        suffix = f"?{params}" if params else ""
        return self._request("GET", f"/v1/findings{suffix}", FindingPage)

    def all_findings(self, *, limit: int | None = None, severity: str | None = None) -> list[Finding]:
        out: list[Finding] = []
        cursor: str | None = None
        while True:
            page = self.list_findings(cursor=cursor, limit=limit, severity=severity)
            out.extend(page.items)
            if not page.next_cursor:
                return out
            cursor = page.next_cursor


class AsyncTracewardenClient(_BaseClient):
    """Asynchronous client backed by ``httpx.AsyncClient``."""

    def __init__(self, base_url: str, *, transport: httpx.AsyncBaseTransport | None = None, **kwargs: Any) -> None:
        super().__init__(base_url, **kwargs)
        self._http = httpx.AsyncClient(transport=transport, timeout=self.timeout, follow_redirects=True)

    async def __aenter__(self) -> AsyncTracewardenClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _authorization(self) -> str | None:
        if self._auth is None:
            return None
        if isinstance(self._auth, CallableAuth):
            return await self._auth.authorization_async()
        return self._auth.authorization()

    async def _request(self, method: str, path: str, model: type[M], *, json_body: Any = _UNSET) -> M:
        auth = await self._authorization()
        has_body = json_body is not _UNSET
        headers = self._headers_for(auth, has_body)
        last: BaseException | None = None
        for attempt in range(1, self.retry.max_attempts + 1):
            try:
                response = await self._http.request(
                    method,
                    self._url(path),
                    headers=headers,
                    content=json.dumps(json_body) if has_body else None,
                )
                return self._decode(response, path, model)
            except httpx.TimeoutException as exc:
                last = TracewardenTimeoutError(f"request to {path} timed out after {self.timeout}s")
                last.__cause__ = exc
            except httpx.HTTPError as exc:
                last = TracewardenNetworkError(f"request to {path} failed: {exc}")
                last.__cause__ = exc
            except Exception as exc:  # noqa: BLE001 - re-raised below when not retryable
                if not self._should_retry(exc):
                    raise
                last = exc
            if attempt >= self.retry.max_attempts:
                break
            hinted = getattr(last, "retry_after_ms", None)
            delay = (
                min(float(hinted) / 1000.0, self.retry.max_delay_s)
                if hinted is not None
                else backoff_delay(attempt, self.retry)
            )
            await asyncio.sleep(delay)
        assert last is not None
        raise last

    async def health(self) -> Health:
        return await self._request("GET", "/healthz", Health)

    async def submit_trace(self, trace: Trace) -> TraceSubmission:
        return await self._request("POST", "/v1/traces", TraceSubmission, json_body=trace.model_dump(mode="json"))

    async def list_findings(
        self, *, cursor: str | None = None, limit: int | None = None, severity: str | None = None
    ) -> FindingPage:
        params = httpx.QueryParams(
            {k: v for k, v in {"cursor": cursor, "limit": limit, "severity": severity}.items() if v is not None}
        )
        suffix = f"?{params}" if params else ""
        return await self._request("GET", f"/v1/findings{suffix}", FindingPage)


def _retry_after_ms(response: httpx.Response) -> float | None:
    seconds = parse_retry_after(response.headers.get("retry-after"), now=datetime.now(timezone.utc))
    return None if seconds is None else seconds * 1000.0
