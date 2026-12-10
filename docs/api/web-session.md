# Web session and API proxy contract

This contract covers the Next.js dashboard boundary. The FastAPI API remains
the source of truth for tenant authorization and resource-level permissions.
The browser never receives the upstream API key after sign-in.

## Configuration

| Variable | Requirement | Purpose |
| --- | --- | --- |
| `TRACEWARDEN_API_URL` | HTTP(S) origin only; no path, query, or fragment | Server-side upstream API origin. Defaults to `http://localhost:8000` for a host-run web server; Docker Compose sets `http://api:8000`. |
| `TRACEWARDEN_WEB_SESSION_SECRET` | Exactly 32 bytes, supplied as 64 hex characters or base64url | AES-256-GCM key for session-cookie encryption. Generate a unique value per deployment with `openssl rand -hex 32`. |

Both variables are runtime-only server configuration. Do not prefix them with
`NEXT_PUBLIC_` or provide them as frontend build arguments.

## Routes

| Method and path | Authentication | Request | Response and behavior |
| --- | --- | --- | --- |
| `POST /api/auth/session` | Same-origin `Origin` required | JSON `{ "apiKey": "..." }`, at most 4 KiB | Validates the key with upstream `GET /api/v1/me`; returns `{ "identity": ... }` and sets the session cookie. The key is not included in the response. |
| `GET /api/auth/session` | Session cookie | No body | Revalidates the key with upstream `GET /api/v1/me`; returns `{ "identity": ... }`. Expired or rejected sessions return 401 and clear the cookie. |
| `DELETE /api/auth/session` | Same-origin `Origin` required | No body | Clears the local session cookie and returns `{ "signedOut": true }`. It does not revoke the upstream API key. |
| `GET/POST/PUT/PATCH/DELETE /api/backend/{path}` | Session cookie | Up to 10 MiB for methods with a body | Proxies only API v1 paths to the configured upstream origin, adds `Authorization: Bearer ...` server-side, preserves the query string, and returns the upstream status/body. |

For dashboard resources, both `/api/backend/v1/...` and
`/api/backend/api/v1/...` map to upstream `/api/v1/...`. Other paths are
rejected with 404. The proxy times out after 30 seconds, does not follow
redirects, and forwards only selected request and response headers. Mutating
proxy requests require a same-origin `Origin` header. GET requests rely on the
HttpOnly, SameSite cookie and upstream authorization.

## Cookie and transport

The cookie is named `tracewarden_api_session`, scoped to `/api`, HttpOnly,
SameSite=Strict, and has a 12-hour maximum lifetime. It is Secure in production.
It contains an authenticated encrypted credential and expiry timestamp; the
raw API key is never placed in browser storage or JavaScript-readable cookies.
Changing the session secret invalidates existing cookies.

Use HTTPS in deployed environments. The cookie encryption key and upstream
API URL must be configured only on the web server. The upstream API must still
enforce tenant and role permissions for every request.

## Error responses

Errors are JSON objects with an `error` code. The session and proxy routes use:

| Status | Error codes | Meaning |
| --- | --- | --- |
| 400 | `invalid_json`, `api_credential_required`, `invalid_api_credential` | Sign-in body is invalid. |
| 401 | `invalid_api_credential`, `api_session_required`, `api_session_expired` | Sign-in failed or no valid session exists. |
| 403 | `same_origin_required`, `workspace_access_denied` | Origin check failed or upstream denied access. |
| 404 | `api_route_not_found` | Proxy path is outside API v1. |
| 413 | `request_too_large` | Request body exceeds the route limit. |
| 502 | `invalid_identity_response`, `unexpected_api_redirect` | Upstream response did not meet the contract. |
| 503 | `session_encryption_unavailable`, `identity_service_unavailable`, `api_service_not_configured`, `api_service_unavailable` | Session key or upstream service configuration is unavailable. |
| 504 | `upstream_timeout` | Upstream did not respond within 30 seconds. |

The proxy preserves upstream status codes such as 400, 401, 403, 404, and 429.
An upstream 401 also clears the local cookie. Clients should honor upstream
`Retry-After` when present; retry non-idempotent writes only when they provide
and the upstream honors an idempotency key.
