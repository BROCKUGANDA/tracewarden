# TRACEWARDEN - pitch

**One-liner.** The security-intelligence subnet for AI agents: miners analyze
agent execution traces, validators score them on evidence, and security teams
get an auditable verdict - not confident prose.

## Problem

Autonomous agents act with real permissions: they call tools, move data and
follow instructions found in untrusted content. After an incident - or before
one - teams need to know what the agent actually did and whether it was
dangerous. Today that means noisy logs, or an LLM that sounds confident and
cites nothing. Neither survives an audit.

## Solution

TRACEWARDEN normalizes an agent's execution into a **trace**, has a
decentralized network of miners analyze it, and scores each miner on whether
its findings are **grounded in evidence**. The enterprise product surfaces
traces, findings, evidence checks and incidents to security teams.

1. Ingest: OTLP, JSON and agent-framework adapters normalize traces through
   the FastAPI service or the TypeScript/Python SDKs.
2. Analyze: miners compete on the open subnet, answering validator
   challenges over HMAC-authenticated HTTP.
3. Score: the validator verifies every cited event, computes a six-component
   composite, and sets chain weights.
4. Act: the dashboard gives analysts the investigation workspace, evidence
   vault, remediation replay and incident flow.

## Why a subnet

An open market of analyzers beats any single vendor model - but only if
scoring can't be gamed. The composite (detection 0.30, evidence 0.20,
remediation 0.20, calibration 0.15, false-positive 0.10, latency 0.05) is a
pure function of response, trace and versioned weights, so every validator
scores identically. Fabricated findings are punished by contradiction-aware
evidence verification, overconfident miners lose on calibration (ECE/Brier),
noise loses on `1 - FDR`, and registration cost caps Sybil plays. Weights are
data, never hardcoded, so methodology changes stay auditable.

## Proof today

- Live product at <https://tracewarden.aiazimara.com>: API, dashboard and
  all workspace areas; full test suites green (per-suite evidence in
  `docs/planning/task-register.md`).
- Real chain client over Bittensor SDK v11: live testnet metagraph reads;
  devnet registration, stake and on-chain weight submission (tx
  2045927-0006) verified end to end.
- Signature demo: five competing miner personas, real validator scoring,
  flagged fabrication and penalized noise, deterministic weights - see
  `scripts/demo/` and `/research/signature-demo`.

## Business model

Two engines: subnet emissions reward miners for good analysis, and the
commercial platform (multi-tenant API, dashboard, plans as data,
entitlements, metering, PayStack + Dodo payment adapters) sells the product to
security teams. Open-source core (Apache-2.0).

Monetization path on chain: Bittensor **Gamma** — USD-valued service credits
minted by burning SAMURAI alpha (1 gamma per US$1 of burned alpha) — becomes
the metering layer for analysis. Customers hold gamma in per-hotkey deposits
and spend it at services published on the subnet via the GammaPrecompile
(`0x…0814`); card billing (PayStack, live) covers fiat onboarding until gamma
is enabled network-wide and on the subnet (currently `GammaDisabled` on
testnet netuid 311 — root + subnet-owner toggle).

## Status and next steps

- Track 1 (Bittensor subnet) submission; live at the domain above.
- Testnet: SAMURAI registered on netuid 311, UID 20 (extrinsic 8615438-0007);
  SAMU ERC-20 on the Subtensor EVM (chain 945) at
  `0x4a9b3ac30ce2d7da963010cdb6a2d55e58d14bf7` (tx 0xb019e35b…fdd71).
- Next: public GitHub repo, demo video, live adversarial miners on testnet,
  mainnet subnet registration (needs mainnet TAO), gamma enablement at launch.
- Full disclosure of what is live vs simulated: `DISCLOSURE.md`.
