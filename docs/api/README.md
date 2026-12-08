# API

The API is a FastAPI service in `services/api` exposing the TRACEWARDEN
platform to the web dashboard, the SDKs and customer integrations.

## OpenAPI

FastAPI generates the OpenAPI schema from the code. When the API runs:

- Schema: `GET /openapi.json`
- Interactive docs: `GET /docs` (Swagger UI), `GET /redoc`

The schema is the contract; client SDKs (`packages/typescript-sdk`,
`packages/python-sdk`) are generated/validated against the shapes it serves.
CI diffs the exported schema against the committed copy when one exists.

## Base URL and health

- Local: `http://localhost:8000`
- Health check: `GET /healthz` → `{"status": "ok"}`

## Authentication

Requests carry a bearer token in the `Authorization` header:

```
Authorization: Bearer <api-key>
```

The SDKs read `TRACEWARDEN_API_KEY` from the environment when no key is passed
explicitly. Unauthenticated local instances may allow anonymous access; never
assume that in production. 401/403 responses map to `TracewardenAuthError` in
both SDKs.

## Versioning

- The path prefix `v1` (`/v1/...`) is the **API major version**. Breaking
  changes ship under a new prefix; within `v1` changes are additive.
- The **wire protocol** between miners and validators is versioned separately
  by `PROTOCOL_VERSION` (`packages/shared-types`), currently `1.0.0`.
- The **trace schema** is versioned by `schema_version` on each trace
  (`1.x.y` supported).
- Deprecations are announced in release notes and kept for at least one minor
  release.

## Endpoints (v1)

| Method | Path            | Purpose                                     |
| ------ | --------------- | ------------------------------------------- |
| GET    | `/healthz`      | Liveness/readiness                          |
| POST   | `/v1/traces`    | Submit a normalized trace for analysis      |
| GET    | `/v1/findings`  | List findings (cursor pagination, filters)   |

See the running `/docs` for the authoritative request/response schemas; the
table above mirrors the SDK surfaces.

## Errors

Errors use a JSON envelope:

```json
{ "code": "unauthorized", "message": "invalid api key", "request_id": "..." }
```

| Status | SDK error (TS / Python)                                   |
| ------ | --------------------------------------------------------- |
| 400    | `TracewardenApiError`                                     |
| 401/403| `TracewardenAuthError`                                    |
| 404    | `TracewardenNotFoundError`                                |
| 429    | `TracewardenUnavailableError` (retried, honors `Retry-After`) |
| 5xx    | `TracewardenUnavailableError` (retried)                    |

Both SDKs retry `408/429/5xx` with exponential backoff and jitter, up to
`maxAttempts` (default 3).

## Quick examples

TypeScript:

```ts
import { TracewardenClient } from "@tracewarden/sdk";

const client = new TracewardenClient({ baseUrl: "http://localhost:8000" });
const health = await client.health();
const findings = await client.allFindings({ severity: "high" });
```

Python:

```python
from tracewarden_sdk import TracewardenClient

with TracewardenClient("http://localhost:8000") as client:
    print(client.health())
    for f in client.all_findings(severity="high"):
        print(f.finding_id, f.severity)
```

An async Python client (`AsyncTracewardenClient`) mirrors the same methods.
