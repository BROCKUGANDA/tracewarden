#!/usr/bin/env bash
# Create the SAMURAI (TRACEWARDEN) subnet on Bittensor testnet.
#
# Gates on the live create-cost and the wallet's free balance before
# submitting anything: subnet creation burns the create-cost (measured
# tau1.000000000 on 2026-12-10) plus tx fees, so the coldkey needs the
# cost plus a fee margin free. Nothing is spent when the gate fails.
#
# Funding (manual, external): Miners' Union testnet faucet on Taoswap
# (https://taoswap.org/testnet-faucet) or a Discord testnet-TAO request
# for coldkey 5HVesp5tFrz9XcoYwkva2KKcXCiM8XGftqiHXFqWdP8YguUf.
# Always pass --network test. Usage:
#   scripts/subnet/create_testnet_subnet.sh           # gate check only
#   scripts/subnet/create_testnet_subnet.sh --create  # submit when funded
set -euo pipefail

WALLET="${TW_WALLET:-tracewarden}"
COLDKEY="5HVesp5tFrz9XcoYwkva2KKcXCiM8XGftqiHXFqWdP8YguUf"
BTCLI="${BTCLI:-btcli}"

cost="$("$BTCLI" subnet create-cost --network test 2>/dev/null | awk '/create_cost/{print $2}' | tr -d 'τ')"
balance_line="$("$BTCLI" wallet balance "$COLDKEY" --network test 2>/dev/null | grep -E '^[[:space:]]*free' || true)"
free="$(echo "$balance_line" | awk '{print $2}' | tr -d 'τ')"

echo "create_cost_tao=$cost free_tao=$free coldkey=$COLDKEY"
python3 - "$cost" "$free" <<'PY'
import sys
cost, free = float(sys.argv[1]), float(sys.argv[2])
need = cost + 0.05  # fee margin
if free < need:
    print(f"REFUSING: free tau{free} < cost+fees tau{need:.3f}; fund via the Taoswap testnet faucet first.")
    sys.exit(2)
print("FUNDED: balance covers create-cost plus fee margin.")
PY

if [[ "${1:-}" == "--create" ]]; then
  "$BTCLI" subnet create --network test --wallet "$WALLET" --yes
  echo "created; list subnets with: $BTCLI subnet list --network test"
else
  echo "dry check only; pass --create to submit"
fi
