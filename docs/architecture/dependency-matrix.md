# Dependency and compatibility matrix

Task P0-02 of the implementation register. Every row below is either declared
in a `package.json` / `pyproject.toml` in this repository or was measured on
this host. Ranges are the declared constraints; the "verified" column records
what was actually exercised.

## Toolchain

| Tool | Version verified | Required by | Notes |
| --- | --- | --- | --- |
| Node.js | 26.x | Next.js web app, scripts | The web app also runs under Bun's runtime during tests |
| Bun | 1.4+ | JS workspace install/tests | `bun install`, `bun test`, `bun run --filter` |
| Python | 3.13 | All services and packages | Each service pins `requires-python` in its `pyproject.toml` |
| uv | current | Python envs and lock-free installs | `uv run --project <dir> ...` |
| PostgreSQL | 17.5 | API + migrations | Verified with a real server (41 tables, up/down/up clean) |
| ffmpeg | 9.0.1 | Pitch/demo video pipelines | Only needed for `scripts/pitch-video` and `scripts/demo-video` |
| edge-tts | current | Narration for video scripts | Needs network access to the Microsoft TTS endpoint |

## JavaScript workspace

All workspace packages are linked with `workspace:*`. Next/React/Playwright
are pinned exactly; everything else uses caret ranges.

| Package | Range | Consumed by | Notes |
| --- | --- | --- | --- |
| `next` | 15.1.6 | apps/web | App router; standalone output broken under bun symlinks, see host README |
| `react` / `react-dom` | 19.0.0 | apps/web | |
| `zod` | ^3.23.8 | shared-types, typescript-sdk | Contract schemas |
| `zod` | ^4.6.7 | apps/web | Coexists via per-package resolution; web tests validate the combination |
| `@tanstack/react-query` | ^5.108.6 | apps/web | Server state |
| `zustand` | ^5.1.0 | apps/web | Local state (session store) |
| `framer-motion` | ^15.0.1 | apps/web | Transitions |
| `three` / `@react-three/fiber` / `@react-three/drei` | ^0.187 / ^9.8 / ^10.7 | apps/web | Network Observatory 3D, with 2D fallback |
| `echarts` | ^6.1.0 | apps/web | Charts |
| `@xyflow/react` | ^13.0.3 | apps/web | Execution graph |
| `@radix-ui/react-*` | current | apps/web | Accessible primitives |
| `tailwindcss` | 3.4.17 | apps/web | Styling over the OBSIDIAN SIGNAL tokens |
| `@playwright/test` | 1.65.1 | apps/web | E2E + pitch asset rendering |
| `typescript` | ^5.6.0 | every JS package | `tsc --noEmit` is the typecheck gate |

## Python packages and services

| Component | Python deps (declared) | Notes |
| --- | --- | --- |
| `tracewarden-core` | pydantic >=2.7,<3 | Shared models, evidence verification, scoring |
| `services/api` | fastapi >=0.115, uvicorn[standard], pydantic >=2.7, SQLAlchemy >=2.0, alembic, httpx, cryptography, pyyaml; `postgres` extra: psycopg[binary] >=3.2 | SQLite is the zero-config default; Postgres verified |
| `services/trace-ingestion` | fastapi, uvicorn, pydantic, pydantic-settings, httpx | Redis limiter is a documented seam (see below) |
| `services/miner-runtime` | fastapi, uvicorn, pydantic | Serves the miner HTTP interface |
| `services/validator-runtime` | httpx, pydantic, pytest-asyncio (test) | Bittensor SDK is a separate, WSL/Linux-only install |
| `services/benchmark-foundry` | pydantic | Deterministic benchmark generation |
| `services/evidence-verification` | fastapi, uvicorn, pydantic | Evidence verification engine |
| `services/remediation-sandbox` | fastapi, uvicorn, pydantic, SQLAlchemy | Docker-backed container sandbox is a documented seam |
| `services/demo-personas` | tracewarden-*, pydantic, httpx (test) | Five competing miner personas |
| `packages/python-sdk` | httpx, tracewarden-core (editable) | Sync + async client |

## External systems

The register's SEAM convention applies: an adapter protocol plus a
deterministic local implementation, never a faked integration.

| System | Status on this host | Adapter location |
| --- | --- | --- |
| Bittensor chain | SDK not installable on Windows; verified live from WSL/Linux (testnet reads, devnet weight submission) | `services/validator-runtime/chain` (`BittensorChainClient`, `LocalChainClient`) |
| Payment provider | Dodo Payments is the real provider; live wiring round-trip verified against the test endpoint; Svix-signed webhooks verified offline | `services/api` payments module (`DodoPaymentsProvider`, `LocalPaymentProvider`) |
| PostgreSQL | Real server verified (migrations + full API suite) | `services/api` via SQLAlchemy + Alembic |
| Redis | Not running on this host; API rate limiter ships an in-process adapter; ingestion limiter is a documented seam | `services/api/.../middleware.py`, `services/trace-ingestion/.../ratelimit.py` |
| ClickHouse | No Windows binary, no Docker on this host; analytics-only, the API holds no dependency | deployment configuration |
| S3-compatible storage | MinIO in the docker stack; local filesystem substitute for dev | `services/trace-ingestion` artifact storage |
| Docker | Unavailable on this host | `infrastructure/docker`, `infrastructure/deployment/host` |
| OIDC IdP | Not configured | API auth settings |

## Compatibility rules

- A service may only import another workspace package through its declared
  dependency (Python `[tool.uv.sources]`, JS `workspace:*`).
- The chain SDK stays behind `services/validator-runtime/chain`; no other
  module imports `bittensor` objects.
- The web app never receives hotkeys, private keys or wallet material.
- Upgrading `pydantic` across major versions or Next/React beyond the pinned
  versions is a compatibility change and must re-run the full suites listed
  in the task register.
