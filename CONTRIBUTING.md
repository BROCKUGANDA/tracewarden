# Contributing to TRACEWARDEN

Thanks for helping. This is the short version; the long version is
[`docs/api/developer-onboarding.md`](docs/api/developer-onboarding.md).

## Setup

```sh
bun install
uv sync --project packages/python/tracewarden-core
```

## Checks (must be green before a PR)

```sh
# TypeScript, per package
cd packages/shared-types && bun run typecheck && bun test

# Python
uv run --project packages/python/tracewarden-core pytest -q
```

Every package exposes `typecheck` and `test` scripts; CI runs them across the
workspace.

## Conventions

- TypeScript is strict (`noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`,
  `verbatimModuleSyntax`). Use `import type` for types.
- Python: type hints, pydantic v2.
- Do not duplicate contracts: import from `@tracewarden/shared-types` or
  `tracewarden-core`.
- Tests should catch real bugs. Prefer `bun:test` (TS) and `pytest` (Python)
  with a mock transport rather than hitting the network.
- Never commit secrets. `.env*` is ignored except `.env.example`.

## Workflow

1. Open an issue for non-trivial changes; discuss the design first.
2. Branch from `main`, keep PRs focused.
3. Fill in the PR template checklist.
4. Changes to shared contracts (`packages/shared-types`,
   `tracewarden-core`) ripple everywhere; coordinate with the contracts
   owners in `.github/CODEOWNERS`.
5. Architecture-significant change? Add an ADR (`docs/architecture/adr/`).

## Commit messages

Short imperative subject, then a body explaining the *why* if it is not
obvious. Reference issues with `Closes #123`.

## Code of conduct

Be respectful and assume good faith. Harassment is not tolerated.
