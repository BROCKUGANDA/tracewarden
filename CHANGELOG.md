## v0.4.7 (2026-12-19)

Add light mode with theme toggle and contrast-safe tokens

# Changelog

## v0.5.0 (2026-12-16)

Master-build pass: close-the-loop wiring, missing intelligence surfaces,
and subnet operability. Brand: TRACEWARDEN is the platform, SAMURAI the
subnet commodity/coin, AI Azimara the parent venture.

- **Scoring honesty**: validator component functions promoted to
  `tracewarden-core` (single source); API analysis now persists
  `scoring_mode: evidence_only` with per-component basis instead of a
  silent dummy composite.
- **Evidence consolidation**: integrity-invalid and duplicate-finding
  became canonical core checks (`CHECKS_VERSION` 1.2.0); the evidence
  service delegates verdicts to core and requires internal HMAC auth.
- **Foundry + remediation wired into the API**: `POST
  /benchmarks/datasets/{id}/generate` runs the foundry (all 10 scenarios
  materialised); `POST /remediation/replays` executes the sandbox
  `ReplayEngine` (callers can no longer set replay status); policies gain
  versioned draft/publish/rollback (`policy_versions`).
- **Subnet operability**: miner image installs the `axon` extra;
  `tracewarden_miner.serve_axon` + `scripts/subnet/serve_miner.sh`
  publish endpoints via the v11 intent pipeline (plan-only verified on
  devnet); validator gains `--loop` daemon mode with interval-gated
  submission; discovery no longer silently skips secret-less miners.
- **Frontend integrity**: signup proxy exemption fixed; live
  TraceWorkspace findings/evidence/evaluations panels; Benchmark Foundry
  fixtures removed (live generate + evaluations); inferred subnet edges
  labelled; TAO page through shared `liveRequest` with overview-sourced
  netuid; stale-data labelling (120s) and live-investigation polling;
  dead modules removed.
- **New surfaces**: Warden Intelligence Assistant (read-only,
  citation-validated, audited), cross-investigation Intelligence Graph
  API/UI, Policy Lab UI, public Transparency Center
  (`/api/v1/public/transparency` + `/transparency`).
- **Render**: `tracewarden-ingestion` service added to the blueprint;
  blueprint repo corrected to `edulynklabs1/tracewarden`.
- **Demo**: signature demo fixed (explicit validator signing) and passes
  7/7 against current code; fresh recorded artifact bundled and rendered
  on the signature-demo page (labelled simulated).
- **Devnet drill (2026-12-16)**: metagraph/weights read verified live
  (netuid 3, UID 276); ServeAxon plan accepted; testnet subnet creation
  still gated on faucet funding (free τ0.051 < τ1.050 required).
- Release gate script: `scripts/release-gate.sh`.

## v0.4.7 (2026-12-11)

Audit hardening pass over v0.4.6:

- Provisioned owner credentials (internal `*` scope marker) now pass scope
  checks, so self-serve workspace keys work on scoped routes instead of
  failing with insufficient-scope everywhere except `/me`.
- Production startup refuses the placeholder payment-webhook signing secret
  and requires an HTTPS OIDC issuer; the prod compose stack and release
  workflow now pass `TRACEWARDEN_WEBHOOK_SIGNING_SECRET` through.
- API emits HSTS in production only; `/healthz` reports the serving app's
  configured version instead of the process-global settings cache.
- Secret-valued settings are excluded from reprs; committed OpenAPI schema
  regenerated (gamma balance path); web test corrected to chain-verified
  netuid 693.

## v0.4.0 (2026-12-10)

Completes the remaining brief seams: agent registry, reports, analytics
store, and OIDC SSO.

- **Agent Registry** (`/api/v1/agents` + dashboard page under Organization):
  tenant-scoped registration of declared identity (framework, model,
  environment, declared tools/permissions), optional linkage from traces
  via `agent_id` at ingestion, and derived observed-vs-declared comparison
  (`observed_tools`, `undeclared_tools`, `trace_count`) computed from
  linked trace events — never from self-declaration. Scopes
  `agents:read`/`agents:write` added to the credential catalog.
- **Investigation reports** (`GET /api/v1/traces/{id}/report`): JSON and
  PDF renditions with timeline, findings, payload SHA-256 integrity
  metadata, explicit limitations, and audit logging. PDF generation via
  reportlab (new API dependency).
- **Analytics seam**: bounded in-process local adapter by default;
  ClickHouse HTTP adapter when `TRACEWARDEN_CLICKHOUSE_URL` is set (no
  driver dependency; tenant bound as a query parameter; failures surface
  as 503, never fabricated zeros). Ingestion records volume on both the
  direct and adapter-gateway paths; `GET /api/v1/analytics/trace-volume`
  reports the active backend.
- **OIDC SSO seam**: discovery, PKCE authorize URL, authorization-code
  exchange, and `id_token` verification via JWKS (PyJWT). Endpoints refuse
  503 `oidc-not-configured` until issuer/client are set (validated as a
  set in Settings). Exchange returns verified identity + memberships and
  mints no credential or session.
- Adapter-gateway envelope no longer forwards API-side linkage fields
  (`project_id`/`environment_id`/`agent_id`) to the ingestion service,
  which rejects unknown envelope fields.
- Testnet subnet creation is gated by `scripts/subnet/create_testnet_subnet.sh`
  (live cost/balance check; refuses below cost + fee margin). Re-checked
  2026-12-10: create-cost τ1.0, wallet free τ0.494 — creation remains
  blocked on faucet funding (~τ0.51 short).
- `docs/api/openapi.json` regenerated (55 paths).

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
