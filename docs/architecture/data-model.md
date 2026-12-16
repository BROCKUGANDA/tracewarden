# Data model

The API's persistence layer is SQLAlchemy 2.x declarative models in
`services/api/tracewarden_api/models/`, migrated by Alembic
(`services/api/alembic/versions/`). This page is an entity-relationship
overview; the model files are the source of truth.

## Conventions

- **Primary keys**: UUID strings (`IdMixin.id`, `String(36)`).
- **Timestamps**: `created_at` / `updated_at` (`TimestampMixin`).
- **Tenancy**: every customer-data table carries `tenant_id` →
  `organizations.id` (`TenantScopedMixin`), `ON DELETE CASCADE`, indexed. The
  organization *is* the tenant.
- **Uniqueness is tenant-scoped** where it should be: e.g. the same
  `trace_id` may exist in two tenants
  (`uq_traces_tenant_trace_id`).

## Entity overview

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ MEMBERSHIPS : has
    USERS ||--o{ MEMBERSHIPS : belongs_to
    ROLES ||--o{ MEMBERSHIPS : grants
    ORGANIZATIONS ||--o{ PROJECTS : owns
    PROJECTS ||--o{ ENVIRONMENTS : contains
    ORGANIZATIONS ||--o{ API_CREDENTIALS : issues
    USERS ||--o{ API_CREDENTIALS : owns
    ORGANIZATIONS ||--o{ SUBSCRIPTION_ENTITLEMENTS : subscribes

    ORGANIZATIONS ||--o{ TRACES : ingests
    PROJECTS ||--o{ TRACES : scopes
    ENVIRONMENTS ||--o{ TRACES : scopes
    TRACES ||--o{ TRACE_EVENTS : contains
    TRACES ||--o{ ANALYSIS_TASKS : analyzed_by
    MINER_RESPONSES ||--o{ ANALYSIS_TASKS : input_to
    CHALLENGES ||--o{ MINER_RESPONSES : answered_by
    MINER_IDENTITIES ||--o{ MINER_RESPONSES : produced
    MINER_IDENTITIES ||--o{ MINER_ENDPOINTS : exposes

    ANALYSIS_TASKS ||--o{ FINDINGS : produces
    MINER_RESPONSES ||--o{ FINDINGS : cites
    TRACES ||--o{ FINDINGS : about
    FINDINGS ||--o{ EVIDENCE_REFERENCES : supported_by
    FINDINGS ||--o{ REMEDIATION_PLANS : remediated_by
    TRACES ||--o{ REPLAY_EXECUTIONS : replayed_as

    ANALYSIS_TASKS ||--o{ EVALUATION_RESULTS : scored_by
    MINER_IDENTITIES ||--o{ EVALUATION_RESULTS : earned
    MINER_IDENTITIES ||--o{ MINER_SCORE_HISTORIES : tracked
    EVALUATION_RESULTS ||--o{ MINER_SCORE_HISTORIES : sources
    VALIDATOR_IDENTITIES ||--o{ WEIGHT_SUBMISSION_RECORDS : submits

    BENCHMARK_DATASETS ||--o{ BENCHMARK_VERSIONS : has
    BENCHMARK_VERSIONS ||--o{ GROUND_TRUTH_LABELS : labels
    BENCHMARK_VERSIONS ||--o{ CHALLENGES : defines
    BENCHMARK_VERSIONS ||--o{ EVALUATION_RESULTS : scored_on

    FINDINGS ||--o{ INCIDENTS : escalates_to
    ORGANIZATIONS ||--o{ POLICIES : defines
    ORGANIZATIONS ||--o{ INTEGRATIONS : configures
    ORGANIZATIONS ||--o{ WEBHOOK_SUBSCRIPTIONS : subscribes
    ORGANIZATIONS ||--o{ AUDIT_RECORDS : records
    ORGANIZATIONS ||--o| SUBSCRIPTIONS : billed_by
    SUBSCRIPTION_PLANS ||--o{ SUBSCRIPTIONS : defines
    SUBSCRIPTIONS ||--o{ INVOICES : bills
    INVOICES ||--o{ PAYMENT_TRANSACTIONS : settled_by
    ORGANIZATIONS ||--o{ WEBHOOK_ENDPOINTS : registers
    ORGANIZATIONS ||--o{ WEBHOOK_EVENTS : emits
    WEBHOOK_ENDPOINTS ||--o{ WEBHOOK_DELIVERIES : receives
    WEBHOOK_EVENTS ||--o{ WEBHOOK_DELIVERIES : delivered_as
    WEBHOOK_DELIVERIES ||--o{ WEBHOOK_DELIVERY_ATTEMPTS : logs
    ORGANIZATIONS ||--o{ USAGE_RECORDS : meters
```

Only foreign keys that exist in the models are drawn. `tenant_id` edges to
`organizations` are omitted for readability except on the top-level tenant
entities; every `TenantScopedMixin` table has one.

## Table groups

### Tenancy (`models/tenancy.py`)

| Table | Purpose | Notable constraints |
| --- | --- | --- |
| `organizations` | Tenant root | unique `slug` |
| `users` | Human and service identities | unique `email` |
| `roles` | Fixed catalog: owner > admin > analyst > viewer | unique `slug`, `rank` |
| `memberships` | User ↔ organization with a role | unique (`tenant_id`, `user_id`) |
| `projects` | Grouping inside a tenant | unique (`tenant_id`, `slug`) |
| `environments` | Deploy target of a project | unique (`project_id`, `slug`) |
| `api_credentials` | Hashed API keys | unique `hashed_key`, indexed `prefix` |
| `subscription_entitlements` | Feature limits per period | unique (`tenant_id`, `feature`, `period_start`) |

API keys are stored as SHA-256 hashes plus an indexed prefix; the plaintext is
returned once at creation (`security.py`).

### Traces (`models/traces.py`)

| Table | Purpose |
| --- | --- |
| `traces` | One ingested trace: metadata, `event_count`, full `payload` JSON |
| `trace_events` | Flattened events for querying; `payload` keeps the original |
| `miner_responses` | A miner's `MinerResponse` for a challenge (`payload` JSON) |
| `analysis_tasks` | A queued/running/finished verification job |

`analysis_tasks.status` moves `queued → running → succeeded | failed`; failures
store `error_code` / `error_detail`.

### Findings (`models/findings.py`)

| Table | Purpose |
| --- | --- |
| `findings` | A verified finding: category, severity, confidence, `verification_status` |
| `evidence_references` | Per-finding citations of trace event ids; `resolved` marks whether the id exists |
| `remediation_plans` | Proposed actions with status, priority, owner, due date |
| `replay_executions` | Deterministic replay of a trace for remediation checks |

`findings` is unique on (`tenant_id`, `finding_ref`) where
`finding_ref = "<response_id>:<finding_id>"`.

### Subnet (`models/subnet.py`)

`miner_identities`, `miner_endpoints`, `validator_identities`, `challenges`,
`benchmark_datasets`, `benchmark_versions`, `ground_truth_labels`.
Ground-truth labels are the validator-side secret; they are never part of a
challenge payload.

### Evaluation (`models/evaluation.py`)

| Table | Purpose |
| --- | --- |
| `evaluation_results` | Per-response component scores + composite + `details` |
| `miner_score_histories` | Time series of a miner's score and rank |
| `weight_submission_records` | Recorded chain weight submission (unique per tenant, netuid, epoch) |

Weight submissions carry `status` and an optional `chain_extrinsic`. In this
environment no live chain is available, so records are recorded data, not
chain confirmations.

### Governance (`models/governance.py`)

`incidents`, `policies`, `policy_versions`, `integrations`,
`webhook_subscriptions`, `audit_records`, `usage_records`. Audit and usage
tables are append-only by convention: audit rows are created with their
action, usage rows are de-duplicated by (`tenant_id`, `event_key`).
`policy_versions` stores immutable drafts of a policy's rules
(`draft → published`, rollback repoints the published row and marks the
previous one `rolled_back`), unique per (`policy_id`, `version`).

### Commercial (`models/commercial.py`)

| Table | Purpose |
| --- | --- |
| `subscription_plans` | Versioned plan definitions seeded from `services/api/config/plans.yaml` |
| `subscriptions` | One per tenant; lifecycle `trialing → active → past_due → (active / canceled / expired)` |
| `invoices` | Period invoices with line items and overage totals |
| `payment_transactions` | Provider adapter's record of a payment attempt |
| `webhook_events` | Emitted event, unique per (`tenant_id`, `event_key`) |
| `webhook_endpoints` | Delivery targets with a hashed signing secret and prefix |
| `webhook_deliveries` | One delivery per (endpoint, event), with retry state and dead-letter timestamp |
| `webhook_delivery_attempts` | Per-HTTP-attempt record (status code, duration, signature) |

The plan catalog is data, not code: `load_catalog()` validates it with
pydantic and `seed_catalog()` upserts it into `subscription_plans`, bumping a
plan's `version` when its definition changes so historical subscriptions and
invoices keep pointing at what they were sold under.

## Migrations

The initial schema is `e5f50fe205e4_initial_schema.py`. See the API README for
`alembic upgrade head` and autogenerate commands. SQLite (development) and
PostgreSQL (production target) are both supported; models use portable types
(`String`, `JSON`, `DateTime(timezone=True)`, `Float`, `Integer`).
