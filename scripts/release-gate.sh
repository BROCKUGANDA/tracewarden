#!/usr/bin/env bash
# TRACEWARDEN release gate: TS checks, every Python suite, Forge contracts,
# OpenAPI diff, and (when Docker is available) miner/validator image smokes.
# Any failure exits non-zero. Missing optional tools (forge/docker) are
# reported as SKIP lines — CI must provide them; a skip is never a pass
# claim for that section, it is visible in the output.
#
# Windows note: the validator's bittensor SDK does not build on Windows.
# Set VALIDATOR_NO_SYNC=1 (or TRACEWARDEN_GATE_NO_SYNC=1) to run the
# validator and demo-personas suites (demo depends on the validator)
# against their existing venvs with `uv run --no-sync` (chain tests skip
# without the SDK, exactly as locally before).
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1
FAIL=0

step() {
  echo "== $*"
  "$@" || FAIL=1
}

echo "-- TypeScript --"
step bun run typecheck
step bun run test

echo "-- Python suites --"
PY_PROJECTS=(
  packages/python/tracewarden-core
  packages/python-sdk
  services/api
  services/miner-runtime
  services/validator-runtime
  services/benchmark-foundry
  services/evidence-verification
  services/remediation-sandbox
  services/trace-ingestion
  services/demo-personas
)
for p in "${PY_PROJECTS[@]}"; do
  echo "== pytest $p"
  if [[ ( "$p" == "services/validator-runtime" || "$p" == "services/demo-personas" ) && -n "${VALIDATOR_NO_SYNC:-${TRACEWARDEN_GATE_NO_SYNC:-}}" ]]; then
    (cd "$p" && uv run --no-sync python -m pytest -q) || FAIL=1
  else
    (cd "$p" && uv run python -m pytest -q) || FAIL=1
  fi
done

echo "-- OpenAPI diff --"
if (cd services/api && uv run python -m tracewarden_api.export_openapi > /tmp/tracewarden-openapi.json); then
  if ! diff -u docs/api/openapi.json /tmp/tracewarden-openapi.json > /tmp/tracewarden-openapi.diff; then
    echo "OpenAPI schema drift (regenerate: uv run --project services/api python -m tracewarden_api.export_openapi > docs/api/openapi.json)"
    head -n 40 /tmp/tracewarden-openapi.diff
    FAIL=1
  fi
else
  echo "OpenAPI export failed"
  FAIL=1
fi

echo "-- Forge contracts --"
if command -v forge >/dev/null 2>&1; then
  step bash -c 'cd contracts/evm && forge build && forge test'
else
  echo "SKIP forge (not installed; CI provides Foundry)"
fi

echo "-- Docker smokes --"
if command -v docker >/dev/null 2>&1; then
  step docker build -f infrastructure/docker/miner.Dockerfile -t tracewarden/miner:gate .
  step docker build -f infrastructure/docker/validator.Dockerfile -t tracewarden/validator:gate .
  step bash -c 'docker run --rm tracewarden/validator:gate --help >/dev/null'
else
  echo "SKIP docker (not installed; CI/release workflow builds images)"
fi

if [[ "$FAIL" -ne 0 ]]; then
  echo "RELEASE GATE: FAIL"
  exit 1
fi
echo "RELEASE GATE: PASS (skips listed above, if any)"
