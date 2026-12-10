# Changelog

## v0.3.0 (2026-12-10)

Hardening and completion pass over the v0.2.0 tree.

- **Adapter trace-ingestion gateway** (`POST /api/v1/traces/adapters`): the
  API now forwards adapter envelopes to the private trace-ingestion service
  over a signed, replay-protected internal channel
  (`X-Tracewarden-Tenant/Timestamp/Nonce/Signature`, response signatures
  verified, streamed response size bounded), persists the normalized trace,
  and honours tenant-scoped `Idempotency-Key` replay with payload-conflict
  detection (409 `idempotency-conflict`).
- **Web credential boundary**: API keys no longer ship in browser bundles or
  storage. Sign-in posts to a same-origin session route that seals the key
  (AES-256-GCM, HttpOnly, SameSite=Strict) and proxies API calls server-side
  with Origin checks and bounded bodies.
- **API credential scopes**: route-derived least-privilege scopes enforced
  centrally; legacy empty-scope keys migrated to read defaults; scoped
  issuers cannot delegate permissions they do not hold.
- **Abuse controls**: request body cap (10 MiB, applied at API middleware and
  the bundled Caddy edge), shared Redis per-credential and per-tenant rate
  limits that fail closed in production, security headers at API and edge.
- **Signed webhook delivery**: encrypted-at-rest endpoint secrets, DNS
  validation with connection pinning to public addresses, no redirects, a
  leased delivery worker with retries/dead-lettering, and transactional
  enqueue from analysis/findings.
- **Evidence integrity**: canonical per-event SHA-256 digests sealed at
  ingestion and checked by evidence verification (missing digest caps the
  verdict at partial; mismatch contradicts the finding).
- **Tenant guard**: authenticated SQLAlchemy sessions bind the principal
  tenant; cross-tenant selects are filtered and mismatched flushes rejected.
- Miner string limits enforced recursively; local Compose miner/validator
  env aligned with the runtimes and wallet mounts removed from miners.
- `docs/api/openapi.json` regenerated (48 paths, including the adapter
  gateway); `ProblemError.status_code` alias added for Starlette parity.

## v0.2.0 (2026-12-08)

- Validator metagraph: validators (neurons holding a permit) are no longer
  emitted as miner dispatch targets; neurons without an axon are skipped.
- Validator CLI: `--network` / `TRACEWARDEN_NETWORK` and `--netuid` /
  `TRACEWARDEN_NETUID` choose between the in-process local chain and a real
  Bittensor network, and a warning lists metagraph miners with no dispatch
  secret instead of silently reaching no one.
- Validator CLI covered end to end by `tests/test_cli.py` (local round,
  network wiring against a fake metagraph, no-reachable-miner exit, and a
  loud failure when the chain is unreachable).
- Dependency and compatibility matrix (`docs/architecture/dependency-matrix.md`).
- Acceptance criteria sections for the API, `tracewarden-core` and
  `tracewarden-sdk`; every service README now states its verified checks.
