# Threat model

TRACEWARDEN analyzes untrusted agent traces and depends on an open miner
network. This document covers the threats to the platform itself; the
taxonomy in `packages/security-taxonomy` covers threats TRACEWARDEN *detects*
in customer agents.

## Assets

| Asset                     | Why it matters                                            |
| ------------------------- | --------------------------------------------------------- |
| Customer traces           | Contain real agent activity, possibly sensitive data       |
| Findings / reports        | Security decisions are made from them                     |
| Miner/validator hotkeys   | Control subnet emissions and weight-setting               |
| API keys / tenant state   | Access control boundary                                   |
| Scoring methodology       | Manipulating it distorts emissions and trust               |

## Trust boundaries

- **Client → API**: customers and SDKs; authenticated, untrusted input.
- **API → subnet**: the validator dispatches challenges to miners.
- **Miner → validator**: miners are adversarial; every response is untrusted.
- **Validator → chain**: weight-setting is the economic boundary.
- **Operator → infrastructure**: wallets and secrets.

## Threats and mitigations

### 1. Prompt injection in submitted content

Untrusted text inside a trace (tool output, retrieved documents) attempts to
steer the analysis. *Mitigation:* miners treat trace content as data, not
instructions; analysis prompts delimit untrusted regions; findings must cite
evidence so injected claims without trace support score poorly.

### 2. Malicious miners

A miner returns fabricated findings, inflated confidence, or copies another
miner's answer. *Mitigation:* evidence verification (ADR 0005); calibration
scoring penalizes overconfidence; false-positive scoring penalizes noise;
benchmark versions and scoring versions are recorded per evaluation so
behavior changes are auditable.

### 3. Data exfiltration by miners

A miner returns the trace content verbatim or tries to leak it. *Mitigation:*
miners only see the trace they are challenged with; responses are validated
against the response schema; data classification travels with each event so
restricted traces can be kept off the open network.

### 4. Reward gaming / sybil

One operator runs many miners to capture emissions. *Mitigation:* per-hotkey
scores normalize into u16 weights over the top `uid_max` (`normalize_weights`);
duplicate-response detection and benchmark rotation are applied at the
validator; chain registration cost is the economic sybil barrier.

### 5. Validator manipulation

A validator favors colluding miners or sets weights to distort emissions.
*Mitigation:* published scoring methodology and weights; deterministic
component computation from the shared core; multiple validators with stake
weights; recorded evaluations.

### 6. API abuse

Rate-limit evasion, oversized traces, or unauthenticated access.
*Mitigation:* API key auth, per-tenant rate limits backed by Redis, schema
and size limits on traces (`validateTrace` plus the pydantic models), request
ids for correlation.

### 7. Supply-chain compromise

A malicious dependency in the TS or Python graph. *Mitigation:* single
lockfile, CodeQL scanning, pinned Python ranges, review of new dependencies.

### 8. Secret leakage

Wallet keys or API keys committed or baked into images. *Mitigation:*
`.gitignore` excludes `.env*` except `.env.example`; Dockerfiles never bake
keys; Kubernetes reads secrets from `secretRef`; CODEOWNERS gates
security-sensitive paths.

### 9. Denial of service

A flood of expensive traces starves the API or miners. *Mitigation:* request
timeouts (SDK default 30s), queue backpressure via Redis, per-tenant quotas,
resource requests/limits in Kubernetes.

## Out of scope

- Endpoint compromise on the customer's own agents.
- Bittensor chain consensus failures.
- LLM provider outages (handled as degradation, not a security issue).

## Reporting

See `SECURITY.md` at the repository root and `security-policy.md`.
