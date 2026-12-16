# Product requirements document (PRD)

TRACEWARDEN - decentralized AI-agent security intelligence.
Status: pre-1.0 (`0.5.0`). This PRD describes the product the repository is
building and what exists today; it does not promise dates.

## 1. Vision

Autonomous agents act with real permissions: they call tools, move data and
follow instructions found in untrusted content. Teams deploying them need to
know, after an incident or before one, **what an agent actually did and
whether it was dangerous**, with evidence they can audit.

TRACEWARDEN normalizes an agent's execution into a **trace**, has a
decentralized network of miners analyze it, and scores miners on whether
their findings are **grounded in evidence** rather than merely plausible.
The subnet's incentives make good analysis economically rewarded; the
enterprise product surfaces the results to security teams.

## 2. Goals and non-goals

Goals:

- Evidence-backed agent-trace analysis, scored on the open subnet.
- A verifiable scoring methodology that miners cannot game with confident prose.
- A multi-tenant product API and dashboard for security teams.
- Deterministic, reproducible benchmarks for evaluation.

Non-goals (see "Out of scope" for the full list): endpoint protection on the
customer's own agents, running LLM inference for customers, or custody of
customer wallet keys.

## 3. Personas

| Persona | Needs | Primary surface |
| --- | --- | --- |
| **Security engineer / analyst** (enterprise) | Ingest traces, triage findings, verify evidence, open incidents, export audit | Web dashboard, API/SDK |
| **Agent platform developer** | Instrument agents to emit traces; correlate findings to a deployment | Trace schema, SDKs |
| **Miner operator** | Run a high-quality analyzer, get rewarded, stay within limits | Miner runtime |
| **Validator operator** | Run scoring fairly, submit weights, monitor | Validator runtime |
| **Platform admin** | Manage orgs, members, roles, API keys, policies, webhooks, billing | API |
| **Subnet economics stakeholder** | Understand emissions and anti-gaming | Incentive docs, chain |

## 4. Modules

### 4.1 Contracts and core

- `packages/shared-types`: zod schemas for Trace, TraceEvent, Finding,
  EvidenceRef, Challenge, MinerResponse, ScoringWeights, `PROTOCOL_VERSION`.
- `packages/python/tracewarden-core`: the pydantic mirror plus
  `verify_finding` / `verify_response` (evidence), `composite_score`,
  `calibration`, `normalize_weights`.
- `packages/security-taxonomy`: threat category catalog.
- `packages/design-system`: OBSIDIAN SIGNAL design tokens.

Requirement: one shape, defined once, imported everywhere (`C-1`).

### 4.2 Subnet runtimes

- **Miner runtime** (`services/miner-runtime`): HMAC-authenticated challenge
  intake, replay protection, resource limits, deadline enforcement, pluggable
  analyzers, versioned `MinerResponse`.
- **Validator runtime** (`services/validator-runtime`): challenge issuance,
  bounded-concurrency dispatch, response evaluation across six components,
  suspicion detection, aggregation, weight normalization and submission
  through a `ChainClient`.
- **Benchmark foundry** (`services/benchmark-foundry`): seeded, deterministic,
  labeled, provenance-tracked benchmark datasets with train/validation/hidden
  test splits.

### 4.3 Enterprise platform

- **API** (`services/api`, FastAPI): API-key auth with tenant isolation;
  traces, findings, benchmarks, policies, incidents, audit, usage, webhooks,
  credentials and organizations. Analysis runs through the `AnalysisBackend`
  protocol (default `LocalCoreBackend` over `verify_response`).
- **Web** (`apps/web`, Next.js App Router): 41 nav routes - investigation
  workspace, subnet explorer (R3F), benchmarks, remediation, developer and
  organization settings - with a typed data layer (`MOCK_API` by default,
  `createHttpApi()` for the live API).
- **SDKs**: `@tracewarden/sdk` (TypeScript) and `tracewarden-sdk` (Python).

## 5. Functional requirements

Numbered so the register can track them. "Implemented" means code exists and
tests cover it in this repository.

| ID | Requirement | Status |
| --- | --- | --- |
| C-1 | One contract per shape, shared by TS and Python | Implemented |
| M-1 | Miner authenticates validators with HMAC-SHA256 over a canonical request | Implemented |
| M-2 | Miner rejects replayed nonces and stale timestamps | Implemented |
| M-3 | Miner enforces body size, event count, deadline and finding limits | Implemented (string-length cap declared but not wired) |
| M-4 | Miner returns a schema-valid `MinerResponse` within the deadline | Implemented |
| V-1 | Validator issues signed challenges without leaking ground truth | Implemented |
| V-2 | Validator verifies evidence before crediting a finding | Implemented |
| V-3 | Validator computes six components and a weighted composite | Implemented |
| V-4 | Validator flags fabricated refs and cross-rotation duplicates | Implemented |
| V-5 | Validator normalizes scores to u16 weights and respects the tempo interval | Implemented |
| V-6 | Validator confirms weights on chain | Implemented for the Bittensor adapter; CLI writes require `--submit` and typed confirmation. Mainnet subnet creation/emission writes and Alpha reads are not implemented or verified. |
| A-1 | API authenticates with hashed API keys and enforces tenant isolation | Implemented |
| A-2 | API ingests traces and runs evidence-verified analysis | Implemented |
| A-3 | API provides findings, benchmarks, policies, incidents, audit, usage, webhooks | Implemented (some modules read/record only) |
| A-3b | Billing: plans, subscriptions, invoices, usage reconciliation | Implemented - billing router registered (plans/subscription/invoices/usage); payment provider behind adapter, refuses without credentials |
| A-4 | API delivers webhooks | Implemented - signed delivery, encrypted endpoint secrets, leased worker with retries/dead-lettering; delivery mode is config-gated (`webhook_delivery_mode`, disabled by default) |
| A-5 | API enforces per-credential scopes | Implemented - route-derived scope catalog enforced at the principal dependency; issuers cannot grant scopes they do not hold |
| A-6 | API rate limiting | Implemented - per-credential/IP and per-tenant limits, in-memory (dev) or shared Redis (prod), fail-closed in production |
| B-1 | Benchmarks are deterministic for a given seed | Implemented |
| B-2 | Benchmarks carry ground truth and provenance | Implemented |
| W-1 | Dashboard renders every nav route | Implemented |
| W-2 | Dashboard reads the live API | Adapter exists (`createHttpApi`); default is typed mock data |
| S-1 | SDKs expose the API with retries and typed errors | Implemented |
| X-1 | Warden Intelligence Assistant: read-only, tenant-scoped tools, citation-validated answers, audited queries | Implemented - deterministic local adapter by default; OpenAI-compatible adapter behind env config; no write tools exist |
| X-2 | Cross-investigation intelligence graph over recorded relationships only | Implemented - `/api/v1/graph` BFS over agent/trace/finding/incident/evidence/policy/evaluation/miner records with depth/window/truncation reporting |
| X-3 | Public transparency center with sourced, sample-sized metrics | Implemented - `/api/v1/public/transparency` (unauthenticated, cached) + public page; empty samples report `null`, never zero |
| X-4 | Policy Lab: draft policy versions, sandbox simulation, publish/rollback | Implemented - `policy_versions` lifecycle + replay-backed Policy Lab UI |

## 6. Non-functional requirements

- **Correctness/auditability**: scoring is a pure function of (response, trace,
  weights); `scoring_version` and `benchmark_version` are recorded per record.
- **Security**: untrusted miner responses and traces; no secrets in images;
  hashed API keys; tenant-scoped queries returning 404 for foreign resources.
  See `docs/security/`.
- **Determinism**: benchmarks regenerable byte-for-byte with a pinned
  `--generated-at`; local chain client returns only registered data.
- **Honesty about external systems**: chain, payment and storage integrations
  are adapter seams with deterministic local implementations; no invented
  chain data, emissions or miner results.
- **Portability**: Windows/Linux/macOS developer machines; SQLite for dev,
  PostgreSQL for production; Bun for the TS workspace, uv for Python.
- **Performance**: bounded concurrency and hard deadlines on both sides; body
  and response size caps; no unnecessary copies in the hot path.
- **Accessibility** (web): keyboard navigation, reduced-motion fallbacks, high
  contrast mode.

## 7. Out of scope

- Protecting or sandboxing the customer's own agents (TRACEWARDEN analyzes
  traces; it is not an EDR for agent hosts).
- Hosting LLM inference on behalf of customers.
- Custodying customer hotkeys or funds; payment processing is an adapter seam.
- Bittensor chain consensus itself (assumed correct).
- Legal/compliance certification (SOC 2 etc.) - not claimed.

## 8. Success measures

- Miners cannot gain score from fabricated evidence (proven by the
  `NoisyAnalyzer` adversarial tests in the validator suite).
- A validator round is reproducible from the same benchmark and responses.
- Every customer-facing number in the dashboard is labeled with source and
  mode (`simulated` | `live`).
- Tenant isolation has no known cross-tenant read path (covered by
  `services/api/tests/test_tenant_isolation.py`).

## 9. Related documents

`docs/architecture/README.md` (system diagram), `docs/architecture/data-model.md`,
`docs/economics/incentive-mechanism.md`, `docs/security/threat-model.md`,
`docs/security/security-review.md`, `docs/subnet/bittensor-setup.md`,
`docs/miner-integration-guide.md`, `docs/validator-deployment-guide.md`,
`docs/api/README.md`.
