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
entitlements, metering, Stripe/Dodo payment adapters) sells the product to
security teams. Open-source core (Apache-2.0).

## Status and next steps

- Track 1 (Bittensor subnet) submission; live at the domain above.
- Blocked: testnet NetUID - needs testnet TAO (Discord request; coldkey
  `5HVesp5tFrz9XcoYwkva2KKcXCiM8XGftqiHXFqWdP8YguUf`).
- Next: public GitHub repo, demo video, live adversarial miners on testnet.
- Full disclosure of what is live vs simulated: `DISCLOSURE.md`.
