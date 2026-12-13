# SAMURAI

> Formerly developed under the codename TRACEWARDEN; the subnet commodity and
> product are branded **SAMURAI** (kabuto coin mark). Package and service
> identifiers keep the `tracewarden` name.

Decentralized AI-agent security intelligence: a Bittensor subnet where
miners analyze agent execution traces and validators score them, wrapped by
an enterprise product (API + web dashboard).

> Status: pre-1.0 (`0.4.0`). Contracts, core scoring and the SDKs are in
> place; services are under active development. This README describes what
> exists in the repository, not a roadmap.

> Submission track: **Track 1** - Bittensor subnet. Live at
> <https://tracewarden.aiazimara.com>. What is live, simulated, or still
> missing is stated in [`DISCLOSURE.md`](DISCLOSURE.md).

## Why

Autonomous agents take actions with real permissions: they call tools, move
data, and act on untrusted content. TRACEWARDEN normalizes an agent's
execution into a **trace**, has a decentralized network of miners analyze it,
and scores miners on whether their findings are **grounded in evidence**, not
just plausible. The enterprise product surfaces those findings to security
teams.

## Architecture at a glance

- **Contracts** (`packages/shared-types`, `tracewarden-core`): zod schemas in
  TypeScript, mirrored pydantic models in Python. Single source of truth for
  shapes.
- **Subnet**: validators dispatch challenges to miners; miners return
  findings with evidence; validators verify evidence, compute a composite
  score, and set chain weights.
- **Platform**: a FastAPI service and a Next.js dashboard for customers, with
  PostgreSQL, Redis, ClickHouse and S3-compatible storage.

Full diagram and data flow: [`docs/architecture/README.md`](docs/architecture/README.md).

## Quickstart

Prerequisites: Bun 1.4+, Python 3.13, uv, Docker (optional).

```sh
# TypeScript workspace
bun install
bun run typecheck && bun test

# Python core
uv run --project packages/python/tracewarden-core pytest -q

# Full local stack (API, web, miners, validator, storage, monitoring)
cp infrastructure/docker/.env.example infrastructure/docker/.env
docker compose -f infrastructure/docker/docker-compose.yml up --build
```

Local endpoints: API <http://localhost:8000>, web <http://localhost:3000>,
Grafana <http://localhost:3001>, Prometheus <http://localhost:9090>.

SDKs:

```ts
import { TracewardenClient } from "@tracewarden/sdk";
const client = new TracewardenClient({ baseUrl: "http://localhost:8000" });
const findings = await client.allFindings();
```

```python
from tracewarden_sdk import TracewardenClient
with TracewardenClient("http://localhost:8000") as client:
    findings = client.all_findings()
```

## Repository map

```
apps/
  web/                      Next.js dashboard
packages/
  shared-types/             TS contracts (zod)
  security-taxonomy/        threat category catalog
  design-system/            OBSIDIAN SIGNAL design tokens
  typescript-sdk/           @tracewarden/sdk (fetch + zod client)
  python-sdk/               tracewarden-sdk (httpx client, sync + async)
  python/tracewarden-core/  pydantic models, evidence verification, scoring
services/
  api/                      FastAPI service
  miner-runtime/            miner neuron
  validator-runtime/        validator neuron
  benchmark-foundry/        benchmark generation
infrastructure/
  docker/                   Dockerfiles + docker-compose
  kubernetes/               kustomize base + staging/production overlays
  monitoring/               Prometheus, Grafana, Loki
  database/                 data store notes
  deployment/               deploy runbook
docs/
  architecture/             system diagram + ADRs
  security/                 threat model + security policy
  economics/                incentive mechanism + simulation
  api/                      API reference + onboarding
  operations/               deploy / incident / on-call runbooks
.github/                    CI, CodeQL, PR template, CODEOWNERS
```

## Scoring

Composite score over six weighted components (detection 0.30, evidence 0.20,
remediation 0.20, calibration 0.15, false-positive 0.10, latency/reliability
0.05). See [`docs/economics/incentive-mechanism.md`](docs/economics/incentive-mechanism.md).

## Documentation

- [Product requirements](docs/PRD.md) · [Pitch](docs/pitch.md) · [Demo video script](docs/demo-video-script.md)
- [Architecture](docs/architecture/README.md) · [Data model](docs/architecture/data-model.md) · [ADRs](docs/architecture/adr/)
- [Threat model](docs/security/threat-model.md) · [Security policy](docs/security/security-policy.md) · [Security review](docs/security/security-review.md) · [Remediation register](docs/security/remediation-register.md)
- [Incentive mechanism](docs/economics/incentive-mechanism.md)
- [API](docs/api/README.md) · [Onboarding](docs/api/developer-onboarding.md)
- [Bittensor setup](docs/subnet/bittensor-setup.md) · [Miner integration](docs/miner-integration-guide.md) · [Validator deployment](docs/validator-deployment-guide.md)
- [Operations](docs/operations/README.md) · [Task register](docs/planning/task-register.md)

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md) and
[`docs/api/developer-onboarding.md`](docs/api/developer-onboarding.md).

## Judging the demo

The platform is live at <https://tracewarden.aiazimara.com> (workspace:
`/overview/command-center`) with the API at
<https://tracewarden-api.onrender.com> (OpenAPI: `/docs`).

Judges use a shared demo workspace on a **free trial** of the Research plan:

- **One click:** "Explore the demo workspace" on the login page
  (<https://tracewarden.aiazimara.com/login>) opens it without a credential.
  The demo credential lives only in the server environment
  (`TRACEWARDEN_DEMO_API_KEY`); unset, the button reports that the demo is
  unavailable instead of failing open.
- Every metered action (trace ingestions, analyses, exports) is counted in
  `usage_records` and visible under Organization → Usage & Billing.
- The trial is time-boxed. When it ends the subscription moves to `expired`,
  metered routes answer `402` with an upgrade URL, and an upgrade or paid plan
  restores service. This is the real billing lifecycle, not a mock.

To seed or refresh the demo workspace against a database:

```sh
python -m tracewarden_api.commercial.seed --demo
```

It is idempotent and prints the API key only when it creates one.

## Security

See [`SECURITY.md`](SECURITY.md). Do not open public issues for
vulnerabilities.

## License

Apache-2.0. See [`LICENSE`](LICENSE).
