# TRACEWARDEN Task Register

Execution register for the 272 tasks of `TRACEWARDEN_E2E_Implementation_ToDo_List.docx`
(10 gated phases, G0-G9). The register is the source of truth for what is built.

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
| P0-01 | Inspect repository and inventory features | DONE | Greenfield start recorded; inventory in this register |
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
  `RateLimitMiddleware` (per-credential fixed window, 429 problem+json,
  Retry-After; in-process local adapter, Redis-backed limiter is the
  production swap) in services/api/tracewarden_api/middleware.py; CORS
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
