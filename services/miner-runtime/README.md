# tracewarden-miner-runtime

Subnet miner node for TRACEWARDEN: receives signed challenges from validators,
analyzes the trace under a hard deadline and returns a versioned
`MinerResponse` (the shape defined by `@tracewarden/shared-types` and mirrored
by `tracewarden-core`).

## Architecture

```
HTTP layer (http_app.py)        auth, size limit, JSON, error mapping only
   │
MinerService (service.py)       validate → enforce limits → analyze under deadline
   │
pipeline.validate_challenge    schema (pydantic) + structural trace integrity
   │
Analyzer protocol              pluggable analysis (analyzers/)
```

Decisions live in `MinerService`, not the HTTP layer, so they are testable
without a server.

## Security properties

- **HMAC authentication** (`auth.py`): `X-Tracewarden-Hotkey`,
  `-Timestamp`, `-Nonce`, `-Signature` headers. Signature is
  HMAC-SHA256 over `METHOD \n PATH \n TIMESTAMP \n NONCE \n sha256(body)`,
  computed over the raw body bytes as received.
- **Replay protection**: timestamp skew window plus a TTL nonce store;
  nonces are consumed only *after* signature verification so an attacker
  cannot burn nonces.
- **Resource limits** (`limits.py`): body size enforced on actual streamed
  bytes (not just `Content-Length`), event count, deadline ceiling, finding
  cap.
- **Deadline** (`deadline.py`): analysis runs on a daemon thread; the request
  returns `504` once the budget is exhausted rather than overrunning.
- **Structural trace validation**: duplicate ids, dangling parents, parent
  cycles, foreign trace ids, unsupported schema major.

## Analyzers

| Name | Class | Trade-off |
|------|-------|-----------|
| `rule-based` | `RuleBasedAnalyzer` | Broad recall over ten heuristic rules (tool calls, permission denials, parent/child anomalies, credential exposure, restricted-data egress, resource abuse). |
| `strict` | `StrictAnalyzer` | Only corroborated (precision-2) rules, confidence floor 0.75. High precision, low recall. |
| `noisy` | `NoisyAnalyzer` | Adversarial test double: wraps a real analyzer and injects hallucinated evidence, inflated confidence and duplicates deterministically. Used to prove the validator's evidence verification catches dishonesty. |

Add an implementation to `ANALYZERS` in `analyzers/__init__.py`.

## Run

```bash
uv venv .venv && uv pip install -e ".[test]"
TW_MINER_HOTKEY=5Miner... TW_VALIDATOR_SECRETS=5Validator...=hexsecret .venv/Scripts/python -m tracewarden_miner
.venv/Scripts/python -m pytest
```

Environment: `TW_MINER_HOTKEY`, `TW_MINER_ANALYZER`, `TW_VALIDATOR_SECRETS`
(comma-separated `hotkey=hex_secret`), `TW_MINER_HOST`, `TW_MINER_PORT`.

## Chain integration

Not applicable: a miner has no chain client. Registration and wallet
management belong to the operator tooling; this service is hotkey-agnostic
beyond the identity it reports.

## Notes

`taxonomy.py` mirrors the TypeScript taxonomy ids because Python cannot import
`@tracewarden/security-taxonomy`; keep both in sync.

## Acceptance criteria (verified by `pytest`, 42 tests)

- A request with a bad or missing HMAC signature is rejected; a replayed
  nonce is rejected; a nonce is not consumed before signature verification.
- Oversized bodies are refused on streamed bytes, not `Content-Length`.
- Analysis that exceeds the deadline returns `504` instead of overrunning.
- Structurally invalid traces (duplicate ids, dangling parents, cycles,
  foreign trace ids, unsupported schema major) are refused.
- A `MinerResponse` built by any analyzer validates against the
  `tracewarden-core` schema, and the `noisy` analyzer deterministically
  produces the dishonest shape the validator must catch.
