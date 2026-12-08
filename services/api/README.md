# TRACEWARDEN API (`@tracewarden/api` → `services/api`)

Multi-tenant enterprise API for TRACEWARDEN: trace ingestion, evidence-backed
analysis, findings, benchmarks, policies, incidents, audit exports, usage
metering and webhook subscriptions.

Stack: Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, httpx,
pytest, managed with [uv](https://docs.astral.sh/uv/).

## Layout

```
services/api
├── alembic/                     # migration environment + versions
├── alembic.ini
├── tracewarden_api/
│   ├── main.py                  # create_app() factory, OpenAPI metadata
│   ├── config.py                # pydantic-settings config (TRACEWARDEN_ env prefix)
│   ├── db.py                    # engine/session factory, naming conventions
│   ├── deps.py                  # DB session, API-key auth, tenant+role resolution
│   ├── security.py              # API-key generation / hashing / verification
│   ├── problems.py              # RFC 7807-style problem-details errors
│   ├── middleware.py            # X-Request-ID middleware
│   ├── models/                  # SQLAlchemy 2.x declarative models
│   ├── schemas/                 # Pydantic request/response models
│   ├── routers/                 # versioned HTTP routers (/api/v1)
│   ├── services/                # ingestion, analysis, audit, metering
│   └── analysis/               # AnalysisBackend protocol + LocalCoreBackend
└── tests/                       # pytest + FastAPI TestClient
```

## Setup

Requires Python 3.11+ (developed on 3.13) and uv.

```bash
cd services/api
uv venv .venv
uv sync --dev
cp .env.example .env        # adjust as needed
```

Run the server:

```bash
.venv/Scripts/python.exe -m uvicorn tracewarden_api.main:app --reload --port 8000
```

Docs: OpenAPI at `/openapi.json`, Swagger UI at `/docs`, ReDoc at `/redoc`.

## Database

Local development and tests use SQLite (`TRACEWARDEN_DATABASE_URL=sqlite:///./tracewarden.db`).
For PostgreSQL set the URL and install the driver, which ships as an extra:

```sh
uv sync --project services/api --extra postgres
export TRACEWARDEN_DATABASE_URL="postgresql+psycopg://user:pass@host:5432/tracewarden"
```

Models use portable SQLAlchemy types; Alembic runs in
batch mode on SQLite and in native mode on PostgreSQL.

Apply migrations:

```bash
.venv/Scripts/alembic.exe upgrade head
```

Create a new migration after model changes:

```bash
.venv/Scripts/alembic.exe revision --autogenerate -m "describe change"
```

## Authentication & tenancy

Requests authenticate with an API key, sent as `Authorization: Bearer <key>`
or `X-API-Key: <key>`. Only a SHA-256 hash of each key is stored, plus an
indexed prefix for lookup, so a database leak never exposes usable keys. The
plaintext key is returned exactly once, when it is created.

Each credential resolves to a user and an active membership in one
organization. The organization is the tenant. Roles are `owner > admin >
analyst > viewer`. Every tenant-scoped query filters on `tenant_id`, and a
resource belonging to another tenant is reported as `404` rather than
`403`, so its existence is not disclosed.

## Analysis

`AnalysisBackend` is a protocol. `LocalCoreBackend` is the default: it runs
evidence verification from `tracewarden-core` (`verify_response`) against a
submitted trace and miner response, so findings are grounded in real trace
events. There are no fabricated results. Register additional backends with
`tracewarden_api.analysis.register_backend`.

The Bittensor chain, live payment processors and outbound webhook transport are
not available in this environment. Where they are touched, the code uses an
adapter protocol with a deterministic local implementation (see below) and
never invents chain data, emissions or miner results.

## Commercial platform

Plans, subscriptions, billing, usage metering and webhooks live under
`tracewarden_api/commercial/` and are served by `routers/billing.py`.

**Plan catalog.** `config/plans.yaml` is the single source of truth for the
Research, Developer, Business and Enterprise tiers: prices (minor units),
trials, quotas (analyses, ingestions, exports, retention days, seats),
entitlements and metered overage. `commercial/plans.py` validates it with
pydantic and upserts it into `subscription_plans`; a changed definition
creates a new plan `version` and deactivates the old row, so subscriptions and
invoices pinned to a version keep their history. Nothing hardcodes a price.

```bash
# The catalog is seeded automatically at app startup; to seed manually:
.venv/Scripts/python.exe -m tracewarden_api.commercial.seed
.venv/Scripts/python.exe -m tracewarden_api.commercial.seed --catalog config/plans.yaml
```

**Entitlements and quotas.** `commercial/entitlements.py` resolves the
tenant's plan and current-period usage. Trace ingestion, analysis and audit
export enforce their quota (`ingestions`, `analyses`, `exports`): an
over-quota request gets a `402` problem document (`code: quota-exceeded`) with
`upgrade_url`, `action`, limits and period in the body. A plan that allows
overage (with a metered price) is billed rather than blocked.

**Subscriptions.** `commercial/subscriptions.py` is an explicit state machine
(`trialing -> active -> past_due -> canceled -> expired`) with renewal,
payment-failure dunning and time-based expiry. Endpoints:
`GET/POST /api/v1/billing/subscription`, `/cancel`, `/resume`, `/renew`,
`/entitlements`.

**Billing and payments.** `commercial/payments.py` defines the
`PaymentProvider` protocol, `LocalPaymentProvider` (deterministic, records
state in `payment_transactions`) and `DodoPaymentsProvider`, which calls the
Dodo Payments REST API over `httpx` when `DODO_API_KEY` is set; webhook
signature verification (Svix scheme) works offline with only
`DODO_WEBHOOK_SECRET`. With no credentials it refuses to act rather than
faking a payment. Invoices are
issued from catalog prices plus overage (`commercial/billing.py`); `POST
/api/v1/billing/provider-webhooks/{provider}` verifies signed provider events.
`GET /api/v1/billing/invoices` and `/invoices/{id}` expose history.

**Usage analytics and reconciliation.** `GET /api/v1/billing/usage` is the
per-metric summary for the UI; `GET /api/v1/billing/usage/reconciliation`
proves metered totals against quota and computes billable overage. Metering is
idempotent: `usage_records` has a unique `(tenant_id, event_key)`, so a
duplicated billing event is recorded once.

**Webhooks.** `commercial/webhooks.py` manages endpoints (`/billing/webhook-endpoints`,
secret rotation) and delivers events from the catalog
(`/billing/webhook-events`): `analysis.completed`, `finding.high_severity`,
`incident.critical`, `verification.failed`, `miner.unavailable`,
`network.degraded`, `policy.violation` (plus `subscription.*`). Each delivery
is signed (`X-Tracewarden-Signature: t=<ts>,v1=<hmac-sha256>`) and carries an
idempotency key; failures retry with exponential backoff and end in the
dead-letter queue (`/billing/webhook-deliveries`, `/replay`).

## Tests

```bash
.venv/Scripts/python.exe -m pytest -q
# or: uv run python -m pytest -q
```

## Acceptance criteria (verified by `pytest`, 104 tests)

- Auth: API keys authenticate requests; missing or invalid credentials are
  rejected with 401 problem JSON (`tests/test_auth.py`).
- Tenant isolation: no resource is readable or writable across tenants
  (`tests/test_tenant_isolation.py`).
- Security middleware headers and guards are applied to responses
  (`tests/test_middleware_security.py`).
- Submitted traces validate, persist and are retrievable
  (`tests/test_trace_ingestion.py`).
- Metering is idempotent (a duplicated billing event is recorded once) and
  reconciles against quota (`tests/test_metering.py`,
  `tests/test_billing_metering.py`).
- Plans and entitlements gate features; subscriptions and billing events
  update them (`tests/test_commercial_plans.py`, `tests/test_entitlements.py`,
  `tests/test_subscriptions.py`, `tests/test_billing.py`).
- Webhook deliveries are signed and retried; failures end in the dead-letter
  queue (`tests/test_webhook_delivery.py`).
- Governance and profile endpoints behave per contract
  (`tests/test_governance.py`, `tests/test_me.py`).
- Alembic migrations apply cleanly on PostgreSQL 17.5 (41 tables).

## Acceptance criteria (verified by `pytest`, 104 tests)

- Every protected route rejects a missing or bad credential with 401
  problem+json, and each role only reaches what its scope allows
  (`test_auth.py`, `test_me.py`).
- A request scoped to one tenant can never read or write another tenant's
  agents, traces, findings or billing rows (`test_tenant_isolation.py`).
- Ingested traces are deduplicated by idempotency key and validated against
  the shared schema before storage (`test_trace_ingestion.py`).
- Analysis runs produce findings with evidence references that point at
  events of the submitted trace (`test_analysis.py`).
- Plan entitlements gate features; metered usage is idempotent per event key
  and reconciles to billable overage (`test_commercial_plans.py`,
  `test_entitlements.py`, `test_metering.py`, `test_billing_metering.py`).
- The subscription state machine follows its allowed transitions only, and
  provider webhooks must carry a valid signature to change billing state
  (`test_subscriptions.py`, `test_billing.py`, `test_webhook_delivery.py`).
- Security middleware sets the hardened headers, restricts CORS methods,
  rate-limits per credential with a 429 + `Retry-After`, and governance
  endpoints record an audit entry per mutation (`test_middleware_security.py`,
  `test_governance.py`).
