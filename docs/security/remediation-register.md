# Remediation register

Tracked follow-ups from [`security-review.md`](security-review.md). This
register is maintained by hand; an item is only `Closed` with the evidence
named (test, commit or code path).

Status values: **Open** (not fixed), **In progress**, **Accepted** (risk
accepted, with rationale), **Closed** (fixed, evidence recorded).

| Id | Review | Severity | Status | Item | Evidence of fix |
| --- | --- | --- | --- | --- | --- |
| R-1 | SR-1 | medium | Closed | Enforce scopes for every credential; backfill legacy empty-scope keys to least-privilege reads | `services/api/tracewarden_api/deps.py`; `services/api/alembic/versions/f6a4d3b2c1e0_backfill_legacy_api_scopes.py`; `services/api/tests/test_governance.py`; `services/api/tests/test_scope_migration.py` |
| R-2 | SR-2 | medium | In progress | Validate shared Redis per-tenant quotas in deployment; non-bundled ingress must match or undercut API body cap | `services/api/tracewarden_api/rate_limiting.py`; `services/api/tracewarden_api/deps.py`; `services/api/tests/test_middleware_security.py`; `services/api/tests/test_rate_limiting.py`; `infrastructure/deployment/edge/Caddyfile.tracewarden` (10MB cap aligned to API default); runtime deployment validation remains |
| R-3 | SR-3 | medium | In progress | Deploy the separate leased webhook worker with migrated schema and managed encryption key; rotate pre-migration endpoint secrets; verify production egress | `services/api/tracewarden_api/webhook_worker.py`; `services/api/tracewarden_api/commercial/webhook_transport.py`; `services/api/alembic/versions/d43f1b82cafe_webhook_worker_secrets.py`; local API tests pass; production recipient connectivity and egress policy remain |
| R-4 | SR-4 | medium | In progress | Apply deployment egress restrictions for worker public HTTPS destinations | `services/api/tracewarden_api/commercial/webhook_security.py`; pinned transport in `webhook_transport.py`; `services/api/tests/test_webhook_transport.py`; infrastructure egress policy remains |
| R-5 | SR-5 | low | Closed | Align local Compose miner environment with the runtime and bind the HTTP listener for container networking | `infrastructure/docker/docker-compose.yml`; `infrastructure/docker/.env.example`; runtime contract in `services/miner-runtime/src/tracewarden_miner/__main__.py` |
| R-6 | SR-6 | low | Closed | Remove wallet directory mounts from miners; retain validator wallet access only | `infrastructure/docker/docker-compose.yml`; miner runtime does not read wallet files |
| R-7 | SR-7 | low | Accepted | Keyed hash (HMAC + server pepper) for API keys instead of plain SHA-256 | Rationale: 256-bit random keys make preimage tables impractical; revisit before GA |
| R-8 | SR-8 | low | Closed | Apply baseline security headers at the API and edge; enforce web CSP and same-origin mutation checks | `services/api/tracewarden_api/middleware.py`; `services/api/tests/test_middleware_security.py::TestSecurityHeaders`; `apps/web/src/lib/security-headers.ts`; `apps/web/tests/access.test.ts`; `apps/web/src/lib/server/api-session.ts`; `infrastructure/deployment/edge/Caddyfile.tracewarden` |
| R-9 | SR-9 | info | Accepted | Multi-replica miner nonce store: document that replicas sharing a hotkey need a shared nonce store or sticky routing | Rationale: single-replica deployment is the supported topology today |
| R-10 | §2 | info | In progress | Add ORM tenant filters and write guards to authenticated sessions; evaluate database RLS and trusted worker boundaries | `services/api/tracewarden_api/db.py`; `services/api/tracewarden_api/deps.py`; `services/api/tests/test_tenant_isolation.py`; direct SQL and tenantless worker sessions remain outside this guard |
| R-11 | §4 | medium | Closed | Wire `routers/billing.py` into `API_ROUTERS` (billing and webhook endpoint management are unreachable until then) | `services/api/tracewarden_api/routers/__init__.py`; `services/api/tests/test_billing.py` (Paystack signature and tamper cases); `docs/api/openapi.json` (billing paths) |
| R-12 | §5 | low | Closed | Enforce `max_string_field_chars` across challenge string values | `services/miner-runtime/src/tracewarden_miner/limits.py`; `services/miner-runtime/src/tracewarden_miner/pipeline.py`; `services/miner-runtime/tests/test_pipeline.py::test_string_field_limit_enforced_for_nested_event_values` (12 pipeline tests pass) |
| R-13 | SR-13 | high | Closed | Keep API credentials out of browser bundles and persistent browser storage using an encrypted HttpOnly session and server proxy | `apps/web/tests/server-api.test.ts`; `apps/web/src/app/api/auth/session/route.ts`; `apps/web/src/app/api/backend/[...path]/route.ts` |
| R-14 | SR-14 | medium | Open | Keep resumable uploads private until session metadata and transitions are durable/shared; then test restart and cross-replica recovery | `services/trace-ingestion/src/tracewarden_ingestion/uploads.py`; `infrastructure/kubernetes/README.md` documents the current non-HA boundary |
| R-15 | SR-15 | medium | Closed | Enforce validator response byte limits while streaming, before buffering beyond the cap | `services/validator-runtime/src/tracewarden_validator/dispatch.py:116-132` streams chunks and returns `response body exceeds limit` before appending past `max_response_bytes`; regression `tests/test_dispatch.py::test_oversized_response_rejected` (plus timeout/dispatch cases); validator suite 67 passed / 6 skipped via `uv run --no-sync pytest -q` |
| R-16 | SR-16 | medium | Closed | Cap active and timed-out miner work, and keep synchronous analysis off the async request loop | `http_app.py:120` runs analysis via `asyncio.to_thread` (off the event loop); `service.py:39` bounds work with `BoundedSemaphore(max_concurrent_analyses)`; `deadline.py:49` rejects a full slot with `AnalysisCapacityExceeded` (mapped to 429 + `Retry-After`, `http_app.py:64-67`) and the slot is released in the worker `finally` (`deadline.py:60-62`) so timed-out/abandoned work frees capacity on exit; saturation + recovery test `tests/test_deadline.py`; miner suite 50 passed |

## How to use this register

- Add a row when a review item is accepted; never delete one - mark it closed.
- `Evidence of fix` names the test or code that proves closure, e.g.
  `services/api/tests/test_auth.py::test_scope_enforced`.
- Re-review severity when closing: exploitability may have changed.
