# Credential and infrastructure inventory

Task P0-04 of the implementation register. Every variable the repository
reads, why it exists, and what its absence means. No secret values appear in
this repository; the local defaults are development-only placeholders.

Status legend: **available** (works on this host now), **seam** (adapter
exists, external system unavailable here), **deployment** (needed only for a
real deployment).

## API (`TRACEWARDEN_` prefix, read by `services/api/tracewarden_api/config.py`)

| Variable | Purpose | Default | Status |
| --- | --- | --- | --- |
| `TRACEWARDEN_DATABASE_URL` | SQLAlchemy URL | `sqlite:///./tracewarden.db` | available (SQLite); PostgreSQL verified |
| `TRACEWARDEN_ENVIRONMENT` | Env name; production drops wildcard CORS | `development` | available |
| `TRACEWARDEN_VERSION` | Stamped release version surfaced by `/healthz` | `dev` | deployment |
| `TRACEWARDEN_CORS_ORIGINS` | Comma-separated allowed origins | localhost dev origins | available |
| `TRACEWARDEN_RATE_LIMIT_PER_MINUTE` | Per-identity API limit; 0 disables | `600` | available (in-process adapter; Redis limiter is the production swap) |
| `TRACEWARDEN_WEBHOOK_SIGNING_SECRET` | HMAC secret for payment webhooks | local dev placeholder | must be set in production |
| `TRACEWARDEN_PAYMENT_PROVIDER` | `local` or `dodo` | `local` | local available; dodo needs a key |
| `TRACEWARDEN_DODO_MODE` | `test` or `live` Dodo host | `test` | deployment |
| `TRACEWARDEN_DODO_PRODUCT_MAP` | JSON plan/interval to Dodo product IDs | empty | deployment |
| `DODO_API_KEY` | Dodo REST API key (`sk_test_`/`sk_live_`) | unset | deployment (live wiring verified against the test endpoint) |
| `DODO_WEBHOOK_SECRET` | Svix signing secret for Dodo webhooks | unset | deployment (offline verification tested) |

## Subnet runtime

| Variable | Purpose | Default | Status |
| --- | --- | --- | --- |
| `TRACEWARDEN_NETWORK` | `local`, `testnet`, `devnet`, `mainnet` | `local` | available (local); chain modes seam |
| `TRACEWARDEN_NETUID` | Subnet served by this deployment | empty (CLI default) | deployment; no mainnet netuid exists yet |
| `TRACEWARDEN_WALLET_DIR` | Bittensor wallet directory | `~/.bittensor/wallets` | WSL/Linux only |
| `TRACEWARDEN_WALLET_NAME` / `TRACEWARDEN_HOTKEY_NAME` | Wallet and hotkey names | `miner` / `default` | WSL/Linux only |
| `BT_MAX_SPEND_TAO` | Spend cap enforced by `bt.Policy` around weight/gamma submissions | `1.0` | available |

Wallets and hotkeys are never exposed to the web app, logs or analytics;
signing runs only inside the validator process.

## Local docker stack (`infrastructure/docker/.env.example`)

| Variable | Purpose | Status |
| --- | --- | --- |
| `POSTGRES_PASSWORD` | Postgres container | deployment |
| `CLICKHOUSE_PASSWORD` | ClickHouse container | deployment (analytics only) |
| `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` | S3-compatible artifact storage | deployment |
| `GRAFANA_ADMIN_PASSWORD` | Grafana | deployment |
| `TRACEWARDEN_API_KEY` | Dev API key | available (dev placeholder) |
| `NEXT_PUBLIC_API_URL` | Dashboard to API base URL | available |

## Web

The dashboard needs no secrets. It talks to the API through
`NEXT_PUBLIC_API_URL` and never receives wallet, chain-signing or payment
credentials.

## Missing external dependencies on this host

- Docker (container sandbox, ClickHouse, MinIO): no Docker on this Windows box.
- Redis: no server; in-process limiter adapters are the local path.
- A funded Bittensor testnet wallet: registration is pending the manual
  testnet-TAO request described in `docs/subnet/bittensor-setup.md`.
- An OIDC identity provider: auth settings exist, no IdP is configured.
