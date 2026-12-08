# Disclosure

Submission context and an honest account of what is live, what is simulated,
and what is still missing. Everything claimed here is backed by the evidence
recorded in [`docs/planning/task-register.md`](docs/planning/task-register.md).

## Track and deployment

- **Track**: Track 1 - Bittensor subnet. The subnet lives in
  `services/miner-runtime`, `services/validator-runtime` and
  `packages/python/tracewarden-core`; the enterprise product
  (`services/api`, `apps/web`) wraps it.
- **Live deployment**: the API and web dashboard run at
  <https://tracewarden.aiazimara.com>.

## Chain status

- `BittensorChainClient` is a real implementation over the bittensor v11
  SDK, verified live against the Bittensor testnet (metagraph at block 8.61M:
  90 axon-announced miners, 129 validators; stake and registration reads)
  and end-to-end on Bittensor devnet: hotkey
  `5GuRswcCUpJGSvaGQu9hhpBm9HEcJDHzXKJY5Xv4ehQhHKHH` registered on netuid 3
  as UID 276 (tx 2045821-0007), staked, and weights submitted and revealed
  on chain (tx 2045927-0006; `SubtensorModule.Weights[3][276]` read back).
- **No testnet NetUID is registered yet.** The testnet wallet (coldkey
  `5HVesp5tFrz9XcoYwkva2KKcXCiM8XGftqiHXFqWdP8YguUf`) is funded with τ1.0 on
  testnet (verified at block 8,615,061). Testnet TAO comes from the Miners'
  Union testnet faucet on Taoswap (<https://taoswap.org/testnet-faucet>) or
  a Discord testnet-TAO request; every testnet `btcli` command must pass
  `--network test` (`docs/subnet/bittensor-setup.md` section 4).
- Consequently, the signature demo submits weights through
  `LocalChainClient` (a deterministic local simulator), and its output says
  so in plain text. The orchestrator also attempts the real
  `BittensorChainClient` and records its refusal instead of inventing a
  result.

## AI assistance

This repository was developed with AI coding-agent assistance. Verification
claims are not taken on trust: each suite result in the task register was
re-run on a real machine, and the limits (seams, skips, unavailable
services) are documented there rather than hidden.

## Security disclosure

For vulnerabilities, follow [`SECURITY.md`](SECURITY.md) - coordinated
disclosure, not public issues.
