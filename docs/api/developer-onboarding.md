# Developer onboarding

Welcome to TRACEWARDEN. This gets you from clone to green checks, then points
you at the parts you will actually touch.

## Prerequisites

| Tool   | Version | Notes                          |
| ------ | ------- | ------------------------------ |
| Bun    | 1.4+    | TS workspace, tests            |
| Node   | 26+     | optional, for tooling          |
| Python | 3.13    | services and core              |
| uv     | latest  | Python env + dependency manager |
| Docker | latest  | local full stack (optional)    |

## Setup

```sh
git clone <repo> tracewarden
cd tracewarden
bun install                 # TS workspace
```

Python is per-package with `uv`:

```sh
cd packages/python/tracewarden-core && uv sync
cd ../../../services/api && uv sync        # when services/api exists
```

## Run the checks

```sh
# TypeScript: per package
cd packages/shared-types && bun run typecheck && bun test

# Python
uv run --project packages/python/tracewarden-core pytest -q
```

The root `package.json` also has `bun run typecheck` and `bun test`, which fan
out across the workspace.

## Repository map

```
apps/            deployable frontends (web)
packages/
  shared-types/      zod contracts (source of truth for shapes)
  security-taxonomy/ threat category catalog
  design-system/     OBSIDIAN SIGNAL tokens
  python-sdk/        Python API client
  typescript-sdk/    TS API client
  python/tracewarden-core/  pydantic models, evidence, scoring
services/        api (FastAPI), miner-runtime, validator-runtime, benchmark-foundry
infrastructure/  docker, kubernetes, monitoring, database
docs/            architecture, security, economics, api, operations
```

## Where to start

- **Contracts first.** Read `packages/shared-types/src/` and
  `tracewarden-core/models.py`. Everything else depends on these shapes.
- **Scoring.** `tracewarden-core/evidence.py` and `scoring.py`, then
  `docs/economics/incentive-mechanism.md`.
- **Architecture.** `docs/architecture/README.md` and the ADRs.

## Conventions

- TypeScript is strict (`noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`,
  `verbatimModuleSyntax`). Import types with `import type`.
- Python uses type hints and pydantic v2.
- Each package has `typecheck` and `test` scripts; keep both green.
- Don't duplicate a contract: import from `shared-types` / `tracewarden-core`.
- Tests catch real bugs, not wiring. Use `bun:test` and `pytest`.

## Local full stack

```sh
cp infrastructure/docker/.env.example infrastructure/docker/.env
docker compose -f infrastructure/docker/docker-compose.yml up --build
```

## Before you open a PR

- Tests and typecheck pass.
- No secrets committed (`.env*` is ignored except `.env.example`).
- The PR template checklist is filled in.
