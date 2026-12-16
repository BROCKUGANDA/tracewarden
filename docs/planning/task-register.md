# TRACEWARDEN Task Register

Execution register for the 272 tasks of `TRACEWARDEN_E2E_Implementation_ToDo_List.docx`
(10 gated phases, G0-G9). The register is the source of truth for what is built.

Current section-level coverage of the 26-section master product brief is recorded
in [`master-brief-gap-inventory-2026-12-13.md`](master-brief-gap-inventory-2026-12-13.md).
The historical phase summaries and test totals below are not a live deployment
attestation; use the dated inventory for current gaps and external verification.

## Status legend

- **DONE** - implemented in this repository and verified by the named evidence.
- **PARTIAL** - a working slice exists; the named remainder is missing.
- **SEAM** - the external dependency (Bittensor chain, payment provider, PostgreSQL,
  ClickHouse, object storage, Docker, OIDC IdP) is unavailable here, so an adapter
  protocol plus a deterministic local implementation exists and is documented.
- **DEFERRED** - not built; reason given.
- **PROCESS** - a planning or review activity, not code. Captured in docs.

## Honest limits (restated after the seam-implementation pass)

- 3D scene is WebGL, client-only: covered by build and fallback tests, not exercised by the static build.
- **Bittensor chain**: `BittensorChainClient` is a real implementation over
  the bittensor v11 API, **verified live against the Bittensor testnet**
  (bittensor 11.3.8: netuid 1 metagraph at block 8.61M — 90 axon-announced
  miners, 129 validators, stakes and registration lookups). Windows cannot
  install the SDK (no Windows wheels for `bittensor-core`; source builds are
  execution-blocked by local policy), so it runs in WSL Ubuntu (`~/btenv`)
  or Linux CI, where the full chain test suite passes including the live
  testnet test. Writes (`set_weights`, registration) need a funded wallet
  and refuse with `btcli` instructions until one exists. A testnet wallet now
  exists (WSL `~/.bittensor/wallets/tracewarden`, coldkey
  `5HVesp5tFrz9XcoYwkva2KKcXCiM8XGftqiHXFqWdP8YguUf` + default hotkey, verified
  on-chain at block 8,613,497 with balance 0); the automated faucet is removed
  in v11, so funding is a manual Discord request (docs/subnet/bittensor-setup.md §4).
  **Devnet bring-up (2026-02, verified on-chain):** devnet's standard Substrate
  dev URIs are funded, so the pipeline was brought up there first —
  τ2.0 transferred to the tracewarden coldkey (`//Charlie` →
  `5HVesp5tFrz9XcoYwkva2KKcXCiM8XGftqiHXFqWdP8YguUf`, tx 2045704-0006), hotkey
  `5GuRswcCUpJGSvaGQu9hhpBm9HEcJDHzXKJY5Xv4ehQhHKHH` registered on devnet
  netuid 3 as UID 276 (tx 2045821-0007), τ0.5 staked (tx 2045825-0006).
  Two devnet quirks were diagnosed from chain events and subtensor source and
  are documented in docs/subnet/bittensor-setup.md: (1) the v11 faucet pallet
  is build-feature-only and disabled on every public network; (2) burned
  registration on devnet fails with `Token.BelowMinimum` because the
  min-burn τ0.0005 swap fee (~252 rao) to the raw Aura block-author account is
  below the 500-rao existential deposit and the authority accounts are
  unfunded — fixed by funding all five devnet Aura authority accounts
  (τ0.001 each from `//Charlie`). `NETWORK_URLS` gained `devnet`. The full
  weight pipeline is verified end-to-end on devnet through
  `BittensorChainClient.submit_weights`: submission tx `2045927-0006`
  (block 2045929); netuid 3 runs commit-reveal, so the SDK committed the
  weights timelocked and the chain auto-revealed —
  `SubtensorModule.Weights[3][276] = [(276, 65535)]` confirmed on chain, and
  `last_weight_submission` reads the row back (a hotkey-name-vs-ss58 bug in
  that reader was found and fixed by the live check). Live devnet tests in
  `services/validator-runtime/tests/test_chain.py` assert registration
  (UID 276, stake) and the public weight row; the submit test itself skips
  while the subnet's 100-block weight rate limit window is closed.
  Validator suites: WSL 58 passed + 1 skip, Windows 53 passed + 6 skips.
- **Payment provider**: `DodoPaymentsProvider` (REST checkout with product
  mapping, Svix-signed webhook verification verified offline, refunds; live
  wiring proven by a real round-trip to test.dodopayments.com) and
  `StripePaymentProvider` (REST calls, webhook signature verification
  verified offline, live wiring proven by a real 401 round-trip to
  api.stripe.com) both exist behind
  `TRACEWARDEN_PAYMENT_PROVIDER=local|dodo|stripe`. Without credentials each
  refuses rather than faking a payment.
- **PostgreSQL**: verified against a real PostgreSQL 17.5 server — migrations
  run natively (41 tables, up -> down -> up clean) and the full API suite
  (91 tests) passes with `TRACEWARDEN_TEST_DATABASE_URL` set. CI runs the
  suite on a Postgres 17 service container. ClickHouse remains a seam: no
  Windows binary and no Docker on this host; the API holds no ClickHouse
  dependency, so this affects the analytics deployment only.
- The subnet economics simulation and commercial billing are recorded-data models, not live money.
- One machine, one team, no calendar: effort estimates (S/M/L) and week targets from the
  document are planning inputs, not commitments made here.

## Verified evidence summary (re-verified on this host, 2026-12)

All suites re-run from their own directories via `uv run python -m pytest`
(the `pytest.exe` launcher spawn is blocked on this Windows host; `python -m`
and Linux CI are unaffected). JS suites run via each package's `test` script.

| Suite | Result |
| --- | --- |
| packages/shared-types | 6 bun tests |
| packages/security-taxonomy | 4 bun tests |
| packages/design-system | 2 bun tests |
| packages/typescript-sdk | 13 bun tests |
| apps/web | 46 bun tests; `tsc --noEmit` clean; `next build` succeeds (45 Playwright specs via `bun run e2e` when browsers are available) |
| packages/python/tracewarden-core | 28 pytest |
| packages/python-sdk | 16 pytest |
| services/api | 104 pytest on SQLite (incl. OWASP middleware: security headers, CORS restriction, rate limiting); migrations verified on PostgreSQL 17.5; `alembic upgrade head` clean on both |
| services/miner-runtime | 42 pytest |
| services/validator-runtime | 63 pytest + 6 skips on Windows (incl. CLI local round and real-chain wiring against a fake metagraph); 56 pytest + skips in WSL incl. live testnet metagraph, live set_weights plan-refusal, and live gamma reads (deposit None, spent 0, services {} on netuid 1, mint quote refuses while gamma is disabled) |
| services/benchmark-foundry | 88 pytest |
| services/evidence-verification | 32 pytest |
| services/remediation-sandbox | 64 pytest |
| services/trace-ingestion | 125 pytest (incl. property tests) |
| services/demo-personas | 6 pytest |
| scripts/demo | 7 pytest; runs end to end (default and `--rotate-to`) |
| Live API smoke | `uvicorn tracewarden_api.main:app` boots after `alembic upgrade head`; `/healthz` and `/readyz` 200; unauthenticated `/api/v1/traces` and `/api/v1/billing/plans` return 401 problem+json |
| End-to-end smoke | foundry case -> live miner -> validator -> normalized weights submitted |

Total: 71 JS tests, 575 Python tests (568 + 7 demo). Both totals are sums of
the rows above from a fresh run; validator-runtime counts once (its WSL run is
the same suite).

## Phase 0 - Discovery and Engineering Baseline (G0)

| ID | Task | Status | Evidence / note |
| --- | --- | --- | --- |
| P0-01 | Inspect repository and inventory features | PARTIAL | Section-level snapshot covers all 26 master-brief sections in `docs/planning/master-brief-gap-inventory-2026-12-13.md`; nested acceptance-bullet traceability and release verification remain open |
| P0-02 | Dependency and compatibility matrix | DONE | docs/architecture/dependency-matrix.md: declared ranges from every manifest plus host-verified versions; its tailwind row was corrected to the installed 3.4.17 |
| P0-03 | Confirm Bittensor SDK v11 interfaces | SEAM | SDK not installable here; `BittensorChainClient` seam refuses with a clear message. docs/subnet/bittensor-setup.md |
| P0-04 | Inventory infrastructure and credential gaps | DONE | docs/operations/credentials.md: every env var with its status, plus the externally-blocked items (funded testnet wallet, Docker, Redis, ClickHouse, OIDC IdP) |
| P0-05 | Implementation architecture and dependency graph | DONE | docs/architecture/README.md (service map + mermaid) |
| P0-06 | Initial ADRs | DONE | docs/architecture/adr/0001, 0002, 0005, 0006 |
| P0-07 | Scaffold monorepo | DONE | Root tree: apps/, services/, packages/, infrastructure/, benchmarks/, docs/ |
| P0-08 | OBSIDIAN SIGNAL design tokens | DONE | packages/design-system (2 bun tests) |
| P0-09 | Reproducible local environment | PARTIAL | infrastructure/docker compose; Docker unavailable on this host |
| P0-10 | Per-service acceptance criteria | DONE | Every service README states its verified checks; API, tracewarden-core and python-sdk criteria sections added after re-running their suites (104, 28, 16 passed) |
| P0-11 | Engineering workflow | DONE | CONTRIBUTING.md, .github/pull_request_template.md |
| P0-12 | Gate G0 review | PROCESS | Gate criteria reviewed; waivers recorded above |

## Phases 1-9 (summary)

The detailed per-task rows for Phases 1-9 are maintained incrementally. Where the
document's task is delivered by a service, the row cites the service and its suite
from the evidence table above; where it needs an unavailable external system, it is
marked SEAM with the adapter location.

Delivered (verified):
- Contracts, trace schema, finding/evidence schema, shared TS types, taxonomy, error
  catalog, data model, migrations, SDKs: packages/* and services/api.
- Identity, tenants, RBAC, API credentials, gateway middleware, audit, privacy
  redaction: services/api and services/trace-ingestion.
- Trace ingestion, adapters (OTLP/JSON/agent frameworks/tool-permission),
  validation, normalization, artifact storage: services/trace-ingestion.
- Subnet miner/validator runtimes, scoring, weights, response-integrity checks:
  services/miner-runtime, services/validator-runtime. Weight submission goes
  through the documented v11 intent pipeline (`bt.intents.build('set_weights')`
  → `sub.plan` → `sub.execute`) under a `bt.Policy` spend cap
  (`BT_MAX_SPEND_TAO`, default 1.0 TAO); preflight refusals surface the SDK's
  semantic error code and remediation hint. Verified live: plan with the
  unfunded testnet wallet refuses ("hotkey not registered") and spends nothing.
- Gamma service rail (`chain/gamma_client.py`): reads (deposit, per-customer
  `gamma_spent` usage rows, service listings, mint quotes) and the gated
  `set_service` write through the same plan/execute + Policy pipeline. Reads
  verified live on testnet netuid 1; `set_service` refuses without a funded
  wallet. Gamma minting is currently disabled on testnet — the adapter
  surfaces that as `GammaDisabled` rather than swallowing it.
- Evidence verification engine and remediation sandbox/replay: services/evidence-verification, services/remediation-sandbox.
- Benchmark foundry, hidden sets, deterministic splits: services/benchmark-foundry.
- OBSIDIAN SIGNAL frontend, all nav areas, 3D network view, investigation workspace:
  apps/web.
- Brand identity: custom TRACEWARDEN geometric mark (shield/observation point/trace
  paths) as React component + `/icon.svg` favicon, placed in the sidebar; landing page
  at `/` (hero + client-only WebGL brand signal with static fallback); `/login` and
  `/signup` with local-session forms (explicitly labeled demo mode, no fake backend
  auth); themed `loading.tsx` (root + workspace), `error.tsx`, `global-error.tsx`,
  `not-found.tsx`.
- Commercial platform (plans as data, entitlements, metering, payment adapter,
  signed webhooks): services/api.
- OWASP hardening: `SecurityHeadersMiddleware` (nosniff, frame-deny,
  referrer/permissions/COOP, no-store on `/api/*`) and
  `RateLimitMiddleware` (per-credential/IP and authenticated per-tenant fixed
  windows, 429 problem+json, Retry-After; bounded memory adapter for standalone
  development and shared Redis adapter for Compose/production) in
  services/api/tracewarden_api/middleware.py; CORS
  restricted to implemented methods. Web: RBAC-aware sign-in (session role
  drives nav), topbar shows the live session role, aria-invalid styling,
  mobile auth lockup.
- Signature demo orchestration and walkthrough page: scripts/demo, apps/web.
- Documentation set: docs/ (architecture, ADRs, security, economics, api, operations,
  PRD, guides, planning).

Seams (adapter + local implementation, documented):
- Bittensor chain (metagraph, weights submission): services/validator-runtime/chain —
  real `BittensorChainClient` over the SDK; local `LocalChainClient` for runs.
- Payment provider: services/api commercial payments adapter — real Stripe
  REST client, `LocalPaymentProvider` for local runs.
- PostgreSQL: real server (migrations + full suite verified); SQLite stays the
  zero-config local default. ClickHouse/object storage/Docker/OIDC: configuration
  + local substitutes.

Deferred:
- Live testnet deployment and soak (needs more testnet TAO; the wallet is
  funded with τ1.0 as of block 8,615,061 - exactly the subnet-creation cost,
  so creation waits until the balance covers creation plus fees and stake.
  Fund via the Miners' Union testnet faucet on Taoswap
  (https://taoswap.org/testnet-faucet) or a Discord testnet-TAO request for
  coldkey `5HVesp5tFrz9XcoYwkva2KKcXCiM8XGftqiHXFqWdP8YguUf`; always pass
  `--network test`, see docs/subnet/bittensor-setup.md §4).

Production deployment (57.130.80.158, this session):
- Lean prod stack live on the host via
  `infrastructure/deployment/host/docker-compose.prod.yml`: Postgres 16 +
  Redis 7 (internal), Alembic migrate gate (service_completed_successfully),
  API on host port 8000, Next.js dashboard on host port 3102. All state on
  the 1.7T `/mnt/data` volume; host root disk untouched.
- Verified live: `GET /healthz` → `{"status":"ok","version":"0.1.0"}` from
  outside the host; dashboard serves 200 with HSTS, X-Frame-Options DENY,
  nosniff, Referrer-Policy and Permissions-Policy headers; unauthenticated
  API calls get 401 `application/problem+json` with CORS echoing the
  dashboard origin.
- Host quirks fixed in the images (documented in
  `infrastructure/deployment/host/README.md`): ghcr.io anonymous pulls are
  denied from the host (uv installed from PyPI); bun installs workspace deps
  non-hoisted, so `web.Dockerfile` copies each workspace's `node_modules` and
  runs `next start` (standalone output is broken by bun symlinks); the API
  runs uvicorn through the synced venv and prod uses the
  `postgresql+psycopg://` scheme (psycopg 3 via the `postgres` extra).
- Version promotion: manual for now (sync source → bump `TRACEWARDEN_VERSION`
  → `up -d --build` → check `/healthz`). The automated path
  (`scripts/release.sh` + `.github/workflows/release.yml`: tag → test gate →
  GHCR images → SSH deploy → healthz version check) activates when the
  project lands on GitHub; no git remote exists yet.
- Production bring-up and rollback drill (needs production infrastructure).

Fixes from the 2026-02 re-verification pass:
- `packages/python-sdk/pyproject.toml`: added `[tool.uv.sources]` mapping
  `tracewarden-core` to its local path; without it, dependency resolution
  failed ("tracewarden-core was not found in the package registry").
- `services/api/tracewarden_api/export_openapi.py`: created the module the
  CI `openapi` job invokes; committed `docs/api/openapi.json` (44 paths).
- `.github/workflows/ci.yml`: extended the Python matrix with python-sdk,
  evidence-verification, remediation-sandbox, trace-ingestion and
  demo-personas, so CI enforces every suite in the table above.
- Removed the empty top-level `benchmarks/` directory; benchmark scenarios,
  datasets and evaluation code live in `services/benchmark-foundry`.

Seam-implementation pass (this host, 2026-02):
- `StripePaymentProvider` implemented over the Stripe REST API (httpx): real
  checkout session, invoice, payment-intent and refund calls with
  `Idempotency-Key` headers; full offline webhook signature verification.
  Verified by tests including a live 401 round-trip to api.stripe.com.
- `BittensorChainClient` implemented over `bittensor.Subtensor`: metagraph
  (with axon endpoint mapping), registration lookups, `set_weights` requiring
  a loaded wallet, guarded burn registration. SDK install is execution-blocked
  on this Windows host; the live testnet read-only test skips locally.
- PostgreSQL verification: portable PostgreSQL 17.5 stood up locally; Alembic
  migrations run natively (41 tables, up/down/up clean) and all 91 API tests
  pass against it (`TRACEWARDEN_TEST_DATABASE_URL` in tests/conftest.py).
  `psycopg[binary]` ships as the `postgres` extra. CI gained a `postgres` job.
- ClickHouse remains the only unimplemented infrastructure dependency (no
  Windows binary, no Docker on this host); it is deployment-only.

A row is only ever marked DONE from a gate review with named evidence - never
because code was merged.

## 2026-12 pass: payments, session, brand assets

- **Payment provider**: the Stripe adapter was removed; Dodo Payments
  (`DodoPaymentsProvider`) is the real provider (Svix-signed webhooks,
  checkout-first; REST wiring verified against test.dodopayments.com in the
  earlier pass). `LocalPaymentProvider` remains the zero-config default.
  The local webhook header is `X-Webhook-Signature`; `docs/api/openapi.json`
  was regenerated.
- **Web session**: `stores/session.ts` now owns the signed-in user, role and
  a 12-hour expiry (previously the role lived in the UI-preferences store).
  The workspace shell redirects to /login without a session; the account
  menu has Profile, Settings and Sign out; the profile page edits the
  session and shows its expiry.
- **Brand assets**: favicon.ico (16/32/48), apple-icon.png,
  opengraph-image.png, PWA icons and a manifest are generated from the
  product mark by `scripts/brand/generate_assets.py` (Pillow + cairosvg).
- **Subnet deployment wiring**: the validator CLI reads `TRACEWARDEN_NETUID`
  and `TRACEWARDEN_NETWORK` (`local` | `testnet` | `devnet` | `mainnet`), and
  the docker templates pass both through. A non-local network selects
  `BittensorChainClient` (miners from the real metagraph, dispatch secrets
 from miners.json). Local registration now honors the requested netuid
 (it was hardcoded to 1). Tests: `tests/test_cli_config.py`.

## 2026-12 pass: web credential boundary

- Removed the public build-time API-key path and moved credential validation
  to same-origin Next.js route handlers.
- The API key is encrypted with AES-256-GCM into a 12-hour HttpOnly cookie;
  the browser session stores identity and role only. Authenticated API calls
  go through a bounded, origin-checked server proxy.
- Runtime deployment configuration now carries `TRACEWARDEN_API_URL` and a
  unique `TRACEWARDEN_WEB_SESSION_SECRET`; Docker, host, edge and Kubernetes
  examples use the server-only settings.
- Verification: web TypeScript check passed, 60 web tests passed, and the
  production Next.js build passed. See security review SR-13 and remediation
  R-13.

## 2026-12 pass: API credential scopes

- Added a catalog of resource read/write scopes and route-derived enforcement
  at the shared principal dependency. Role checks remain in force, and `/me`
  remains available for identity and scope inspection.
- New keys default to `traces:read` and `findings:read`; empty, unknown,
  duplicate, and wildcard scopes are rejected. Scoped issuers cannot grant
  scopes they do not hold. The system provisioning flow retains its internal
  full-access wildcard key.
- Existing database rows with empty scopes remain unrestricted for compatibility.
  R-1 stays in progress until those rows are explicitly migrated or revoked.
- Tests added for read/write enforcement, restricted-key delegation, defaults,
  invalid scopes, and revocation. The API suite passed: 131 tests. The committed
  OpenAPI artifact was regenerated from the running app schema.

## 2026-12 pass: API request body limits

- Added `TRACEWARDEN_MAX_REQUEST_BODY_BYTES` with a 10 MiB default and a bounded
  1 KiB–100 MiB configuration range. The API rejects malformed or oversized
  `Content-Length` values before route processing and counts streamed body bytes
  when no usable length is supplied.
- The stream overflow path aborts parsing and returns a structured 413 response;
  middleware tests cover declared and streamed over-limit requests.
- The API suite passed: 134 tests. SR-2 / R-2 remain in progress because the
  existing fixed-window limiter is process-local and keyed by credential or IP,
  not a shared per-tenant limit. Production ingress must also enforce a matching
  or smaller body limit.

## 2026-12 pass: shared tenant rate limits

- Added an atomic Redis fixed-window adapter with SHA-256 bucket keys, bounded
  client timeouts, and fail-closed API behavior. Authenticated requests now
  consume a tenant bucket after access-scope checks; the credential/IP bucket
  remains in place for unauthenticated and per-credential abuse control.
- Production settings require the Redis backend and Redis authentication. Local
  and host Compose stacks enable authenticated Redis; `/readyz` reports Redis
  health, and application startup rejects an unavailable limiter.
- Added coverage for counter sharing and tenant isolation, multi-credential
  tenant quotas, production config validation, readiness, and Redis failures.
  Tests could not be run in this environment because command execution is
  unavailable; R-2 stays in progress until they run and ingress size limits are
  aligned.

## 2026-12 pass: align bundled edge request body limit

- Added a 10,485,760-byte request cap to the bundled Caddy `/api/*` handler,
  matching the API's default 10 MiB middleware cap. Deployments with another
  reverse proxy must enforce an equal or smaller limit themselves.
- Re-ran API middleware security and rate-limit tests: 18 passed. Production
  Redis quota and active ingress still require deployment validation; R-2
  remains in progress.

## 2026-12 pass: migrate legacy API credential scopes

- Removed the authorization bypass for credentials with an empty scope list.
  The Alembic migration assigns the existing limited read defaults to legacy
  empty-scope rows; integrations requiring writes must receive explicitly
  scoped replacement credentials.
- Added a regression check for empty-scope principals and a SQLite migration
  test covering empty, null, and explicitly scoped credentials. Governance and
  migration tests pass: 17 passed. The migration still must be applied to
  deployed databases; migrated keys receive only the default read scopes until
  an owner reissues keys with explicit write permissions.

## 2026-12 pass: repair local miner container configuration

- Local miner Compose services now use the runtime's `TW_MINER_*` and
  `TW_VALIDATOR_SECRETS` variables, listen on the container network interface,
  and map distinct host ports to the shared container port. Removed wallet
  mounts from both miners; the validator retains its wallet mount.
- `.env.example` documents the local validator secret and correct validator
  wallet name. Compose YAML parses and structural checks confirm the miner
  contract and wallet isolation. The Docker CLI is unavailable, so the native
  `docker compose config` check could not run. R-5 and R-6 are closed in the
  security register.
- Miner runtime tests pass: 43 passed. A broad pytest invocation from the
  workspace root initially collected unrelated packages and failed; rerunning
  against `services/miner-runtime/tests` passed.

## 2026-12 pass: close security-header and CSRF documentation gap

- The API middleware sets nosniff, frame, referrer, permissions, and opener
  headers on success and error responses; API tests cover the health and 401
  paths. The web app configures CSP and HSTS and tests their presence. Mutating
  web proxy and session routes enforce same-origin Origin checks.
- The security review and remediation register were stale; updated R-8 to
  Closed with the implementation and test evidence paths. Runtime edge
  deployment verification remains environment-specific. API middleware tests
  pass (15 passed); web header tests are present but could not be run because
  Bun is not installed in this environment.

## 2026-12 pass: add authenticated-session tenant guard

- Authenticated requests bind the principal tenant to the SQLAlchemy session.
  ORM selects against `TenantScopedMixin` receive an automatic tenant filter;
  flushes reject new or dirty tenant-scoped rows owned by another tenant.
- Direct-session tests cover hidden cross-tenant rows and rejected writes; the
  endpoint isolation suite passes (8 passed). The full API suite passes:
  158 tests. Updated the production-settings test fixture to include the
  required authenticated Redis configuration. This does not protect raw SQL or
  tenantless trusted workers, so R-10 remains in progress and is not treated as
  a replacement for PostgreSQL RLS.

## 2026-12 pass: bind evidence verification to event integrity

- Added a versioned canonical SHA-256 event digest contract in `tracewarden-core`.
  API ingestion seals events without a digest and rejects supplied mismatches.
  Evidence verification checks cited events; missing hashes limit the outcome
  to partial verification, and mismatches contradict the finding.
- Bumped the evidence-check version to 1.1.0. API trace-ingestion tests pass
  (11 passed); evidence-verification tests pass (33 passed). Digests detect
  post-receipt mutation but do not prove source truth or resist replacement of
  both event and digest by an attacker with storage write access.

## 2026-12 pass: close stale billing wiring and miner string-limit findings

- The security review had SR-10/R-11 open even though `billing.router` was
  already imported into `API_ROUTERS`; the generated OpenAPI includes billing
  endpoints, and the existing billing tests cover Paystack signature success
  and tampered-body rejection. Closed the stale wiring item with those evidence
  paths. The tests were not re-run in this pass.
- R-12 was still a real gap: `max_string_field_chars` existed in
  `ResourceLimits` but challenge validation never enforced it. Added an
  iterative recursive check over string values before Pydantic parsing and a
  nested event-value regression test. Miner pipeline tests pass: 12 passed.

## 2026-12 pass: legacy webhook destination hardening

- Deprecated the legacy stored-only webhook creation route and documented that
  it does not send outbound requests. New destinations must use HTTPS and reject
  URL credentials, fragments, local hostnames, and non-public IP literals.
- This does not complete SSRF controls for a future sender. DNS pinning,
  redirect policy, and network egress restrictions remain required before an
  outbound delivery transport can use these records.
- Governance tests cover HTTPS acceptance and reject HTTP, local/non-public
  destinations, URL credentials, and fragments. The full API suite passed:
  135 tests.

## 2026-12 pass: signed webhook delivery pipeline

- Reused one HTTPS destination validator across the legacy API, signed endpoint
  API, service layer, and outbound transport. The transport validates every DNS
  answer, pins the socket to a public numeric IP, preserves TLS hostname checks,
  ignores proxy environment variables, and does not follow redirects.
- Added encrypted-at-rest endpoint signing secrets, tenant/endpoint-bound AES-GCM
  ciphertext, persisted delivery leases, a separate worker CLI, and production
  Compose/Kubernetes worker manifests. The worker records preflight failures,
  retries network/timeout/throttling/server errors, and dead-letters permanent
  4xx responses. New existing endpoints require a one-time secret rotation.
- Analysis success/failure and high-severity findings now enqueue tenant-scoped
  webhook events in the same database transaction as their records.
- The API suite passes: 148 tests, with one Starlette/httpx deprecation warning.
  The generated OpenAPI file round-trips against `app.openapi()`, deployment
  YAML parses, and `git diff --check` passes.
- Production egress rules, managed-key provisioning, migration execution, and a
  controlled external-recipient test remain operational release steps. Local
  transport tests are synthetic and do not claim an external endpoint worked.

## 2026-12 pass: adapter gateway completion and v0.3.0 release

- Inventory against the master brief found the adapter-ingestion gateway
  half-built: schemas (`AdapterTraceIngestRequest/Out`), the
  `trace_ingestion_idempotency` model, gateway settings, and tests existed,
  but the `POST /api/v1/traces/adapters` route and its signed internal client
  did not (2 tests failing with 405). Implemented
  `services/api/tracewarden_api/services/ingestion_gateway.py` (HMAC-signed
  requests via `tracewarden-core` internal-auth, nonce replay window on the
  ingestion side, response-signature verification, streamed response cap,
  timeout/unavailable mapping) and the route (tenant-scoped idempotency with
  fingerprint conflict detection, quota, usage, audit). Added
  `ProblemError.status_code` as a Starlette-parity alias.
- Regenerated `docs/api/openapi.json` (48 paths, now including
  `/api/v1/traces/adapters`); export verified deterministic (two runs
  byte-identical) for the CI diff job.
- Full re-verification this pass: API 166 passed; trace-ingestion 136;
  miner 43; validator 63 passed + 6 skipped; benchmark-foundry 88;
  evidence-verification 33; remediation-sandbox 64; core 28; python-sdk 16;
  demo-personas 6; web 61 bun tests + `tsc --noEmit` clean + `next build`
  green; TS packages pass. Secret scan over tracked files finds only test
  fixtures and docs mentions. `.idea/` and `scripts/tmp/` added to
  `.gitignore` (IDE state and scratch logs are not release inputs).
- **GitHub Actions blocker (account-level, not workflow code)**: every run
  in repo history is `startup_failure` with zero jobs, including GitHub's
  own Dependabot/Dependency Graph dynamic workflows; the workflow files
  themselves pass `actionlint` clean and YAML parsing. Until the account's
  Actions spending limit/budget is fixed in GitHub billing settings, the
  tag-driven release train cannot execute, so v0.3.0 is promoted by the
  documented manual host path (sync, env merge, compose up, `/healthz`
  check). The release workflow's host `.env` template was updated to include
  `REDIS_PASSWORD` and `TRACEWARDEN_WEBHOOK_SECRET_ENCRYPTION_KEY`, which
  the current prod compose requires (repo secrets must be created before
  the automated path is used).
- Host promotion for v0.3.0 additionally requires merging three new
  variables into the host `.env` (they are absent from the 0.2.4-era file):
  `REDIS_PASSWORD`, `TRACEWARDEN_WEBHOOK_SECRET_ENCRYPTION_KEY`, and
  `TRACEWARDEN_WEB_SESSION_SECRET` (all generated on-host, never committed).
  The legacy `NEXT_PUBLIC_TRACEWARDEN_API_URL` / `NEXT_PUBLIC_TRACEWARDEN_API_KEY`
  entries are obsolete under the web credential boundary and are left in
  place (unused) rather than rewritten blindly.
- **Promotion executed (v0.3.0)**: committed as `2d26ec4`, tagged `v0.3.0`,
  pushed to GitHub. Because Actions cannot run (above), promoted manually:
  `git archive v0.3.0` synced to the host with a clean extract (an overlay
  sync first failed the web build on stale deleted files from the 0.2.4-era
  tree - promotion syncs must delete removed files), host `.env` preserved
  and merged, `docker compose up -d --build`. Verified on-host and from
  outside: `/healthz` reports `0.3.0`, `/readyz` ok (database + Redis rate
  limiter), Alembic at `b65a0e3c9f21`, webhook worker running, web 200,
  unauthenticated `/api/v1/traces` correctly returns 401 problem+json.

## 2026-12 pass: agent registry, reports, analytics seam, OIDC seam (v0.4.0)

- **Agent Registry**: `agents` table + migration `c71e9a4d5b32` (also adds
  nullable `traces.agent_id`), CRUD at `/api/v1/agents` with
  `agents:read`/`agents:write` scopes, tenant isolation, and derived
  `trace_count`/`observed_tools`/`undeclared_tools` computed from linked
  trace events. Dashboard page at `/organization/agents` (nav route 43)
  with a live registration form; demo mode is labelled and non-persisting.
- **Reports**: `GET /api/v1/traces/{id}/report` returns JSON or PDF
  (reportlab) with timeline, findings, payload SHA-256, limitations, and
  audit. Format version `1.0` pinned in config.
- **Analytics seam**: `services/analytics.py` — bounded local adapter
  (default) and ClickHouse HTTP adapter (no driver dep, bound tenant
  parameter, fail-closed 503s). Ingestion recording wired into both trace
  paths; `GET /api/v1/analytics/trace-volume` names the active backend.
- **OIDC seam**: discovery/PKCE/exchange/JWKS verification (PyJWT);
  503 `oidc-not-configured` until configured as a set; callback mints no
  credential/session by design. Not yet web-wired (web owns sessions).
- **Testnet NetUID**: re-checked live 2026-12-10 (block 8,626,988): free
  τ0.494 vs create-cost τ1.000000000 + fees. Blocked on faucet funding;
  `scripts/subnet/create_testnet_subnet.sh` gates submission on the live
  balance and was verified to refuse at the current balance.
- Verification: API 173 passed (incl. 7 new feature tests); web 61 passed,
  typecheck clean, production build green; OpenAPI regenerated (55 paths,
  deterministic).
- **Promotion executed (v0.4.0)**: committed `dfa4b67`, tagged and pushed;
  promoted manually (Actions still account-blocked) via clean-extract sync.
  Host `.env` cleanup done at promotion: obsolete `NEXT_PUBLIC_*` entries
  removed (pre-change backup at `/tmp/tw-host.env.bak-0.4.0-pre` on the
  host). Verified: `/healthz` reports `0.4.0`, `/readyz` ok, web 200,
  `/api/v1/agents` correctly 401 unauthenticated, OIDC `/configured`
  reports `false` (seam unconfigured, as designed).

## 2026-12 pass: agent registry, reports, analytics, OIDC SSO

Inventory against the master brief found a half-finished, unwired pass:
agent-registry model/router/schemas/migration, a reports router, an
analytics service, and an OIDC service existed as uncommitted files but
were not registered in `API_ROUTERS`, had no endpoints for analytics/OIDC,
no `agent_id` on trace ingestion, a migration that failed on SQLite
(`ALTER ADD FOREIGN KEY` unsupported), and an `AgentOut` that could not
validate (`registered_at` required before assignment). Completed:

- **Agent registry** (`/api/v1/agents`, scopes `agents:read|write`):
  register/list/get/update/delete with declared tools/permissions.
  Traces link via `agent_id` on both ingestion paths (tenant-validated,
  404 otherwise); observed/undeclared tools are derived from linked
  trace events. Migration `c71e9a4d5b32` uses Alembic batch mode;
  verified up -> down -> up on SQLite. Web: Agent Registry page
  (`/organization/agents`, nav now 43 routes) over the live API with a
  register-agent form; no session shows an explicit message, not demo rows.
- **Investigation reports** (`GET /api/v1/traces/{id}/report?format=json|pdf`):
  timeline, findings, payload SHA-256 integrity metadata, limitations;
  tenant-scoped and audited. PDF via reportlab (new dependency).
- **Analytics seam**: `GET /api/v1/analytics/trace-volume` over a bounded
  local adapter or ClickHouse HTTP (`tracewarden.trace_ingestion_daily`,
  init SQL in `infrastructure/clickhouse/init/`, mounted in compose).
  Recording is best-effort after commit (Postgres metering stays
  authoritative); queries surface store failures as 503, never fake zeros.
- **OIDC SSO seam**: `/api/v1/auth/oidc/configured|authorize-url|exchange`
  over discovery + code exchange (PKCE S256 supported) + JWKS id_token
  verification (PyJWT). Unconfigured deployments refuse with
  `503 oidc-not-configured`. A successful exchange returns the verified
  identity and existing memberships only — it mints no credential and
  sets no session (web tier owns sessions). Settings validate the three
  OIDC variables as a set.
- Verification: API suite 173 passed (7 new in
  `tests/test_agents_reports.py`: CRUD/conflict, tenant isolation +
  viewer read-only, undeclared-tool surfacing, JSON+PDF report,
  analytics volume + isolation, OIDC refusal + mocked exchange);
  web `tsc --noEmit` clean, 61 bun tests pass, `next build` green;
  `docs/api/openapi.json` regenerated deterministically (55 paths);
  `uv.lock` updated for reportlab/PyJWT. Still seams by necessity: a
  real IdP and a reachable ClickHouse are deployment inputs, not code.

## 2026-12-16 master-build baseline (Step 0 re-run)

Re-run on this host from `C:\TRACEWARDEN` (per-project dirs, `uv run
python -m pytest`; validator via `uv run --no-sync` because the Windows
venv has no `bittensor` — source build of `bittensor-core` is blocked
on this host, chain tests skip):

| Suite | Result |
| --- | --- |
| TS typecheck (all workspaces) | 0 |
| JS tests (packages + web) | 98 pass (design-system 2, shared-types 6, security-taxonomy 4, sdk 14, web 72) |
| packages/python/tracewarden-core | 33 passed |
| packages/python-sdk | 16 passed |
| services/api | 283 passed |
| services/miner-runtime | 50 passed |
| services/validator-runtime | 73 passed, 6 skipped |
| services/benchmark-foundry | 88 passed |
| services/evidence-verification | 33 passed |
| services/remediation-sandbox | 64 passed |
| services/trace-ingestion | 152 passed (includes uncommitted user changes to `service.py`/`test_idempotency.py`, preserved untouched) |
| services/demo-personas | 6 passed |
| scripts/demo | **7 errors (pre-existing defect)**: `ValueError: weights must not be empty` in `submit_weights` — owner: master-build Step 10 |

Total: 98 JS + 798 Python passed (+6 skipped). Git remote present:
`origin https://github.com/edulynklabs1/tracewarden.git` (note:
`render.yaml` still names `BROCKUGANDA/tracewarden` — corrected in
Step 5). Pre-existing uncommitted work preserved: k8s deployment
yamls (3 files), `services/trace-ingestion/src/.../service.py`,
`tests/test_idempotency.py`, untracked `commercial/siem_soar.py` +
`tests/test_siem_soar.py` (the latter two are inside the 283 API count).
Brand reconciliation: TRACEWARDEN = platform, SAMURAI = subnet
coin/commodity, AI Azimara = parent venture. Contradictory public
testnet NetUID claims (693 vs 311) removed from landing/invest/faq/
legal/site-shell/llms.txt/services specs; only the devnet-verified
identity (netuid 3, UID 276, txs `2045821-0007`/`2045927-0006`) is
asserted until Step 9 re-verifies a testnet NetUID.

## 2026-12-16 master-build final (Steps 1-11)

Release-gate sections (`scripts/release-gate.sh`, this host):

| Section | Result |
| --- | --- |
| TS typecheck + bun tests | typecheck 0; 98 JS tests pass (web 77) |
| tracewarden-core | 33 passed |
| python-sdk | 16 passed |
| services/api | 301 passed |
| services/miner-runtime | 53 passed |
| services/validator-runtime | 77 passed, 6 skipped (no-sync; no bittensor wheel on Windows) |
| services/benchmark-foundry | 88 passed |
| services/evidence-verification | 35 passed |
| services/remediation-sandbox | 64 passed |
| services/trace-ingestion | 152 passed (user's uncommitted changes preserved) |
| services/demo-personas | 6 passed |
| scripts/demo (WSL btenv, current code) | 7 passed |
| OpenAPI diff | clean (regenerated, new routes included) |
| Forge | 33 passed |
| Docker smokes | SKIP on this host (no Docker); CI/release workflow builds images |

Gate caveat: the single-process gate run on Windows was completed in two
parts because `uv sync` for demo-personas tries to build `bittensor-core`
from source (blocked on Windows); the script now supports
`VALIDATOR_NO_SYNC=1` for validator+demo-personas, and the demo suite was
additionally verified on current code in WSL (7/7). Docker image smokes
remain CI-only from this host.

Devnet drill (Step 9): PARTIAL - live devnet read (UID 276, weights row
visible), ServeAxon plan accepted; --apply requires a reachable miner IP;
testnet creation gated at free τ0.051 < τ1.050 required.

Deployment (2026-12-16, verified live): commits `571d661` (master build),
`bb86b16` (blueprint repo correction), `8a145ff` + `b7889d8` (live-DB
drift repairs) pushed to both `edulynklabs1/tracewarden` (origin) and
`BROCKUGANDA/tracewarden` (the repo Render services actually build).
Render API (`srv-dces2bk0916s7390bv50`) and web
(`srv-dces2f5g1s2s738hmicg`) deploys of `b7889d8` are Live; new
`tracewarden-ingestion` service (`srv-dcgufovlot8c739a8go0`) and
`tracewarden-redis` KV (`red-dcgujco473hc73ciq69g`) created via CLI.
Verified live: `/readyz` ok, `/api/v1/public/transparency` 200,
`/transparency` page 200, adapter-ingestion round trip
`POST /api/v1/traces/adapters` → 201 (after repairing drifted
`trace_ingestion_idempotency` schema on the live DB). GitHub Actions
shows pre-existing `startup_failure` runs (also on 2026-12-15, before
this build; workflow files unchanged) — CI health is not claimed.
