# API

The API is a FastAPI service in `services/api` exposing the TRACEWARDEN
platform to the web dashboard, the SDKs and customer integrations.

Signed endpoint management, worker setup, request verification, and retry
behavior are documented in [webhook delivery](webhook-delivery.md).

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

## Roles

Every credential belongs to a user with one role in the tenant. Roles are
ranked; a check for a minimum role passes for that role and every higher one.

| Role | Rank | May |
| --- | --- | --- |
| `owner` | 3 | Everything, including subscription/billing management and granting `owner` |
| `admin` | 2 | Members (except owners), API credentials, policies, webhooks, benchmarks, audit export, billing webhook endpoints |
| `analyst` | 1 | Ingest and analyze traces, create/update incidents and agents |
| `viewer` | 0 | Read tenant data, including its own plan, entitlements and usage |

Owners cannot be removed or have their role changed by anyone, including
other owners (`409`); only an owner may grant `owner` (`403` otherwise). The
role matrix is pinned by `services/api/tests/test_rbac_roles.py`.

## Credential scopes

The API checks both the caller's role and the credential's scope. A role
cannot grant access omitted by the key, and a scope cannot exceed the caller's
role. `GET /api/v1/me` remains available to every valid credential so clients
can inspect the key's identity and assigned scopes.

Read methods require `resource:read`; writes require `resource:write` for the
matched API v1 route. Supported resources are `traces`, `findings`,
`credentials`, `organizations`, `benchmarks`, `policies`, `incidents`,
`webhooks`, and `billing`. `audit:read` and `usage:read` are read-only scopes.
Unmapped authenticated routes require the generic `api:read` or `api:write`
scope. The provisioning flow's internal owner credential can carry `*`; API
credential creation rejects that wildcard.

New credentials default to `traces:read` and `findings:read`; an explicit
empty scope list is invalid. A caller may delegate only scopes it already
holds. The migration `f6a4d3b2c1e0` backfills legacy empty-scope credentials to
those read-only defaults; credentials requiring writes must be reissued with
explicit scopes. See [the security review](../security/security-review.md#12-api-credential-scopes).

## Trace event integrity

On API ingestion, events without an `integrity_hash` receive a canonical
`sha256:<lowercase-hex>` digest over the JSON representation of the event with
the `integrity_hash` field omitted, using sorted keys and compact separators.
Supplied hashes must match this contract or the trace is rejected. Evidence
verification recomputes hashes for cited events: missing hashes prevent a
`verified` verdict and mismatches contradict it. A digest detects changes
after TRACEWARDEN receives the event; it does not attest to the truth of the
source event or protect against an attacker who can replace both event and
digest in storage.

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
| GET/POST/PATCH/DELETE | `/v1/agents` | Agent registry: declared tools vs tools observed in linked traces (`undeclared_tools`) |
| GET    | `/v1/traces/{trace_record_id}/report?format=json\|pdf` | Investigation report (timeline, findings, payload SHA-256 integrity metadata, limitations) |
| GET    | `/v1/analytics/trace-volume?days=N` | Per-tenant daily ingestion volume (`backend: local\|clickhouse`) |
| GET    | `/v1/auth/oidc/configured`, `/v1/auth/oidc/authorize-url` | OIDC SSO status and authorization URL (PKCE supported) |
| POST   | `/v1/auth/oidc/exchange` | Exchange an authorization code; returns verified identity + existing memberships, mints no credential |
| POST   | `/v1/assistant/query` | Warden Assistant (read-only): cited answer + `confidence_state` + tool calls; scope `findings:write` (route-derived) |
| GET    | `/v1/graph?kind=agent\|finding\|miner&depth=1..3&window_days=N&limit=N` | Intelligence graph over recorded relationships only (`source_kind: recorded`) |
| GET    | `/v1/public/transparency` | Public methodology metrics (unauthenticated, cached 300s); every metric carries value/n/window/source/observed_at |
| POST   | `/v1/benchmarks/datasets/{id}/generate` | Run the foundry for a dataset version (scenario, count, seed); scope `benchmarks:write` + admin |
| POST/GET | `/v1/policies/{id}/versions`, `.../publish`, `/rollback` | Policy version lifecycle (draft → published, rollback repoints) |
| POST   | `/v1/remediation/replays` | Engine-computed replay (`passed`/`failed` from the sandbox; caller-set status is rejected) |

See the running `/docs` for the authoritative request/response schemas; the
table above mirrors the SDK surfaces.

Traces link to a registered agent via `agent_id` on `POST /v1/traces`
(and the adapter-ingestion request); unknown or cross-tenant agent IDs are
rejected with 404. New credential scopes: `agents:read`, `agents:write`
(analytics rides on `usage:read`). OIDC endpoints refuse with
`503 oidc-not-configured` until `TRACEWARDEN_OIDC_ISSUER_URL`,
`TRACEWARDEN_OIDC_CLIENT_ID`, and `TRACEWARDEN_OIDC_CLIENT_SECRET` are all
set; analytics uses ClickHouse over HTTP when
`TRACEWARDEN_CLICKHOUSE_URL` is set (table:
`infrastructure/clickhouse/init/001_trace_ingestion_daily.sql`) and a
bounded in-process adapter otherwise, which the response labels.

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

## Web dashboard session and proxy

The browser dashboard does not receive or store an API bearer key. It submits
the key once to the same-origin Next.js session endpoint; the server validates
it against `GET /api/v1/me` and stores it in an encrypted, HttpOnly cookie.
Dashboard API calls use the same-origin BFF proxy, which adds the bearer token
server-side. See [the web credential contract](web-session.md) for route
schemas, limits, cookie attributes, and failure behavior.
