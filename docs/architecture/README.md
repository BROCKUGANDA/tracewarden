# Architecture

TRACEWARDEN is a decentralized AI-agent security intelligence platform: a
Bittensor subnet where miners analyze agent execution traces and validators
score them, wrapped by an enterprise product (API + web dashboard).

## Repository shape

It is a Bun-workspace monorepo:

- `packages/` shared libraries: TypeScript contracts (`shared-types`), the
  threat taxonomy (`security-taxonomy`), design tokens (`design-system`), the
  Python domain core (`python/tracewarden-core`), and the client SDKs
  (`typescript-sdk`, `python-sdk`).
- `apps/` deployable frontends (the web dashboard).
- `services/` deployable backends: the FastAPI `api`, the `miner-runtime` and
  `validator-runtime` neurons, and the `benchmark-foundry` that produces
  benchmarks.

## System architecture

```mermaid
flowchart TB
  subgraph Clients
    Web["Web dashboard<br/>(Next.js)"]
    SDK["SDKs<br/>(TypeScript / Python)"]
    Ops["Customer agents /<br/>SIEM integrations"]
  end

  subgraph Platform["TRACEWARDEN platform"]
    API["API service<br/>(FastAPI)"]
    PG[("PostgreSQL<br/>state")]
    RD[("Redis<br/>queue / cache")]
    CH[("ClickHouse<br/>traces & events")]
    S3[("MinIO / S3<br/>artifacts")]
  end

  subgraph Subnet["Bittensor subnet"]
    VAL["Validator<br/>scoring + weights"]
    M1["Miner 1"]
    M2["Miner 2"]
    MN["Miner N"]
    CHAIN[("Bittensor chain<br/>metagraph / emissions")]
  end

  subgraph Obs["Observability"]
    PROM["Prometheus"]
    GRAF["Grafana"]
    LOKI["Loki"]
  end

  Web --> API
  SDK --> API
  Ops --> API
  API --> PG
  API --> RD
  API --> CH
  API --> S3
  VAL -- challenges --> M1
  VAL -- challenges --> M2
  VAL -- challenges --> MN
  M1 -- responses --> VAL
  M2 -- responses --> VAL
  MN -- responses --> VAL
  VAL <--> CHAIN
  VAL --> API
  API --> PROM
  VAL --> PROM
  PROM --> GRAF
  LOKI --> GRAF
```

## Data flow

1. A customer (or the SDK) submits a normalized **Trace** of agent events to
   the API (`POST /v1/traces`).
2. The API persists the trace and dispatches **Challenges** to miners, using
   Redis for the work queue.
3. Miners analyze each challenge and return a **MinerResponse** with
   findings, each finding citing **evidence** (event ids in the trace).
4. The validator verifies evidence, computes score components, and combines
   them into a composite score (see `docs/economics/`).
5. Composite scores become chain weights via normalization
   (`normalize_weights`); the chain governs emissions.
6. Findings are returned to the customer through the API and dashboard.

## Core contracts

The single source of truth for data shapes is `packages/shared-types` (zod
schemas) mirrored by `tracewarden-core` (pydantic v2). Services import these
rather than redefining shapes. `PROTOCOL_VERSION` tracks the miner/validator
wire protocol.

## Design principles

- **Evidence-first scoring.** A plausible narrative without grounded
  evidence earns little credit. See `adr/0005-evidence-first-scoring.md`.
- **Adapter seams.** Chain, payment and inference integrations sit behind
  interfaces with deterministic local implementations. See
  `adr/0006-bittensor-adapter-seam.md`.

## Where to go next

- `adr/` architecture decision records
- `data-model.md` entity-relationship overview of the API models
- `../security/threat-model.md` threat model
- `../economics/incentive-mechanism.md` scoring and anti-gaming
- `../api/README.md` API surface and versioning
- `../operations/` deploy, incident and on-call runbooks
- `../PRD.md` product requirements
