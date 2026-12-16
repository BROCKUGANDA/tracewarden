# Credential and infrastructure inventory

Task P0-04 of the implementation register. Every variable the repository
reads, why it exists, and what its absence means. No secret values appear in
this repository; the local defaults are development-only placeholders.

Status legend: **available** (works on this host now), **seam** (adapter
exists, external system unavailable here), **deployment** (needed only for a
real deployment).

## API (TRACEWARDEN_ prefix, read by services/api/tracewarden_api/config.py)

| Variable | Purpose | Default | Status |
| --- | --- | --- | --- |
| TRACEWARDEN_DATABASE_URL | SQLAlchemy URL | sqlite:///./tracewarden.db | available (SQLite); PostgreSQL verified |
| TRACEWARDEN_ENVIRONMENT | Env name; production drops wildcard CORS | development | available |
| TRACEWARDEN_VERSION | Stamped release version surfaced by /healthz | dev | deployment |
| TRACEWARDEN_CORS_ORIGINS | Comma-separated allowed origins | localhost dev origins | available |
| TRACEWARDEN_RATE_LIMIT_PER_MINUTE | Per-credential/IP and authenticated per-tenant limit per minute; 0 disables | 600 | local memory adapter available; shared Redis needs deployment |
| TRACEWARDEN_RATE_LIMIT_BACKEND | `memory` for standalone development or `redis` for shared counters | memory | production requires `redis` while rate limiting is enabled |
| TRACEWARDEN_REDIS_URL | Redis connection URL for rate-limit counters | empty | Compose is configured for authenticated internal Redis; live service is not available on this host |
| TRACEWARDEN_BENCHMARK_ROOT | Root for foundry-generated benchmark artifacts (per-tenant subdirs) | benchmarks-generated | available |
| TRACEWARDEN_ASSISTANT_MODEL_URL / TRACEWARDEN_ASSISTANT_MODEL_KEY / TRACEWARDEN_ASSISTANT_MODEL_NAME | Optional OpenAI-compatible model for the Warden Assistant; empty URL selects the deterministic local adapter | empty / empty / default | local adapter available without credentials |
| TRACEWARDEN_EVIDENCE_SHARED_SECRET | Internal HMAC secret for the evidence-verification service (env name on that service) | empty (verify endpoints refuse 401) | deployment |
| TRACEWARDEN_VALIDATOR_INTERVAL_S | Seconds between validator loop rounds | 600 | available |
| TRACEWARDEN_MINER_PUBLIC_IP | Public IP published by serve_miner.sh / serve_axon | empty (required) | operator host only |
| TRACEWARDEN_REDIS_CONNECT_TIMEOUT_SECONDS / TRACEWARDEN_REDIS_SOCKET_TIMEOUT_SECONDS | Bounded Redis connect and operation timeouts | 1 second each | configured; live failure behavior remains unverified here |
| TRACEWARDEN_MAX_REQUEST_BODY_BYTES | Maximum API request body, including streamed bodies | 10485760 (10 MiB) | available; configure ingress or reverse proxy to the same or a smaller limit |
| TRACEWARDEN_WEBHOOK_SIGNING_SECRET | HMAC secret for payment webhooks | local dev placeholder | must be set in production |
| TRACEWARDEN_WEBHOOK_SECRET_ENCRYPTION_KEY | AES-GCM key material for signing secrets persisted for delivery workers | local dev placeholder | must be set to a managed random value in production; API and worker must match |
| TRACEWARDEN_WEBHOOK_DELIVERY_MODE | Worker transport mode: `disabled`, `local`, or guarded `http` | disabled | production Compose sets `http`; local transport never opens a socket |
| TRACEWARDEN_PAYMENT_PROVIDER | local or dodo | local | local available; dodo needs a key |
| TRACEWARDEN_DODO_MODE | test or live Dodo host | test | deployment |
| TRACEWARDEN_DODO_PRODUCT_MAP | JSON plan/interval to Dodo product IDs | empty | deployment |
| DODO_API_KEY | Dodo REST API key (sk_test_/sk_live_) | unset | deployment (live wiring verified against the test endpoint) |
| DODO_WEBHOOK_SECRET | Svix signing secret for Dodo webhooks | unset | deployment (offline verification tested) |

## Subnet runtime

| Variable | Purpose | Default | Status |
| --- | --- | --- | --- |
| TRACEWARDEN_NETWORK | local, testnet, devnet, mainnet | local | available (local); chain modes seam |
| TRACEWARDEN_NETUID | Subnet served by this deployment | empty (CLI default) | deployment; no mainnet netuid exists yet |
| TRACEWARDEN_WALLET_DIR | Bittensor wallet directory | ~/.bittensor/wallets | WSL/Linux only |
| TRACEWARDEN_WALLET_NAME / TRACEWARDEN_HOTKEY_NAME | Wallet and hotkey names | miner / default | WSL/Linux only |
| BT_MAX_SPEND_TAO | Spend cap enforced by bt.Policy around weight/gamma submissions | 1.0 | available |

Wallets and hotkeys are never exposed to the web app, logs or analytics;
signing runs only inside the validator process.

## Local docker stack (infrastructure/docker/.env.example)

| Variable | Purpose | Status |
| --- | --- | --- |
| POSTGRES_PASSWORD | Postgres container | deployment |
| REDIS_PASSWORD | Authenticated Redis service | deployment (local placeholder only) |
| CLICKHOUSE_PASSWORD | ClickHouse container | deployment (analytics only) |
| MINIO_ROOT_USER / MINIO_ROOT_PASSWORD | S3-compatible artifact storage | deployment |
| GRAFANA_ADMIN_PASSWORD | Grafana | deployment |
| TRACEWARDEN_API_KEY | API service credential | available (dev placeholder; server-side only) |
| TRACEWARDEN_API_URL | Upstream API origin used by the Next.js server proxy | local stack: http://api:8000 |
| TRACEWARDEN_WEB_SESSION_SECRET | 32-byte key encrypting the web API session cookie | required by web sign-in; generate with openssl rand -hex 32 |

## Web

The dashboard sends credentials to same-origin Next.js route handlers. The
server validates each API credential, encrypts it into an HttpOnly session
cookie, and attaches it to upstream API requests. The browser bundle contains
neither the upstream API URL nor an API key. The session encryption key is
server-only and must be unique per deployment.

## Missing external dependencies on this host

- Docker (container sandbox, ClickHouse, MinIO): no Docker on this Windows box.
- Redis: no server; in-process limiter adapters are the local path.
- A funded Bittensor testnet wallet: registration is pending the manual
  testnet-TAO request described in docs/subnet/bittensor-setup.md.
- An OIDC identity provider: auth settings exist, no IdP is configured.
