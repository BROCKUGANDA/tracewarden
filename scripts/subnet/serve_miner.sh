#!/usr/bin/env bash
# Publish a running TRACEWARDEN miner's axon endpoint on a Bittensor network
# (ServeAxon intent, SDK v11). Dry-run (plan only) by default; --apply asks
# for typed confirmation "SERVE MINER <network> <netuid>" before executing.
#
# Operator-run on the miner host (WSL/Linux with the axon extra installed):
#   scripts/subnet/serve_miner.sh                                   # plan only, devnet netuid 3
#   TRACEWARDEN_MINER_PUBLIC_IP=203.0.113.10 scripts/subnet/serve_miner.sh --network devnet --netuid 3 --apply
set -euo pipefail

cd "$(dirname "$0")/../.."

NETWORK="${TRACEWARDEN_NETWORK:-devnet}"
NETUID="${TRACEWARDEN_NETUID:-3}"
APPLY=0
EXTRA_ARGS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --network) NETWORK="$2"; shift 2 ;;
    --netuid) NETUID="$2"; shift 2 ;;
    --apply) APPLY=1; shift ;;
    *) EXTRA_ARGS+=("$1"); shift ;;
  esac
done

: "${TRACEWARDEN_MINER_PUBLIC_IP:?Set TRACEWARDEN_MINER_PUBLIC_IP to the miner's public IP}"

if [[ "$APPLY" -eq 1 ]]; then
  uv run --project services/miner-runtime --extra axon python -m tracewarden_miner.serve_axon \
    --network "$NETWORK" --netuid "$NETUID" --apply "${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"}"
else
  echo "dry run: plan only (pass --apply to execute after typed confirmation)"
  uv run --project services/miner-runtime --extra axon python -m tracewarden_miner.serve_axon \
    --network "$NETWORK" --netuid "$NETUID" "${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"}"
fi
