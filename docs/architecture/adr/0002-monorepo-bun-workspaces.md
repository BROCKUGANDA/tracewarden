# 0002: Monorepo with Bun workspaces

- Status: Accepted
- Date: 2026-12-08

## Context

TRACEWARDEN ships one TypeScript contract layer consumed by a web app, SDKs
and (via mirrored pydantic models) Python services. Splitting these into
separate repositories would force versioned package releases for every
contract tweak and let the TypeScript and Python definitions drift.

## Options

1. **Polyrepo** - independent versioning, heavier coordination, drift risk
   between TS and Python contracts.
2. **Single package** - simple, but one repo-wide dependency graph and no
   per-package typecheck/test isolation.
3. **Monorepo with Bun workspaces** - one lockfile, workspace protocol for
   internal deps, per-package scripts, atomic contract changes.

## Decision

We use a Bun-workspace monorepo (`package.json` declares
`workspaces: ["apps/*", "packages/*"]`). Internal packages depend on each
other through `workspace:*`. Each package owns its `package.json`, a
`typecheck` (`tsc --noEmit`) and a `test` (`bun test`) script, so CI and
developers can run them in isolation.

Python stays in the same tree under `packages/python/` and `services/`, with
its own `pyproject.toml` per package managed by `uv`.

## Consequences

- A contract change lands atomically across TS and Python consumers.
- One `bun install` and one lockfile at the root.
- CI must use `bun run --filter` to run per-package scripts.
- Workspace roots must stay flat enough that `bun install` resolves every
  package in one pass.
