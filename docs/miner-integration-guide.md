# Miner integration guide

How to write, run and self-test a TRACEWARDEN subnet miner. The reference
implementation is `services/miner-runtime` (`tracewarden_miner`).

## 1. Protocol

A validator sends a **Challenge** and a miner answers with a
**MinerResponse**. The wire shapes live in
`packages/shared-types/src/miner.ts` (zod) and are mirrored by pydantic in
`packages/python/tracewarden-core/src/tracewarden_core/models.py`
(`MinerResponse`, `Finding`, `EvidenceRef`). `PROTOCOL_VERSION` is `1.0.0`
(`packages/shared-types/src/miner.ts`, `tracewarden_miner/service.py`).

### Challenge (validator → miner), `POST /v1/challenge`

| Field | Type | Notes |
| --- | --- | --- |
| `challenge_id` | string | `chal-<20 hex>` |
| `protocol_version` | string | Only major `1` is accepted |
| `benchmark_version` | string | Recorded for provenance |
| `issued_at` | ISO datetime | |
| `nonce` | string | ≥ 16 chars, single use |
| `trace` | object | `trace_id`, `schema_version`, `source_system`, `submitted_at`, `events[]` |
| `analysis_profile` | string | `default` or `strict` |
| `deadline_ms` | int > 0 | Analysis budget for this request |

The challenge payload is built by
`tracewarden_validator.challenge.issue_challenge`. Ground truth is **never**
included.

### MinerResponse (miner → validator)

| Field | Type | Constraints |
| --- | --- | --- |
| `response_id` | string | unique per response |
| `challenge_id` | string | must equal the challenge's |
| `protocol_version` | string | `1.0.0` |
| `miner_hotkey` | string | your identity |
| `responded_at` | ISO datetime | |
| `latency_ms` | int ≥ 0 | measured analysis time |
| `verdict` | enum | `malicious` / `benign` / `inconclusive` |
| `overall_confidence` | float [0,1] | |
| `findings` | array | each with a **unique** `finding_id` |
| `notes` | string | free text, default `""` |

A `Finding` has `finding_id`, `category` (a
`packages/security-taxonomy` id), `severity`
(`critical|high|medium|low|info`), `confidence` [0,1], `evidence[]`,
optional `policy_reference` and `recommended_action`, and `summary`.
Each `EvidenceRef` has `event_id`, `relationship` and `supporting` (default
true); duplicate (`event_id`, `relationship`) pairs inside a finding are
rejected by the model validator.

**Evidence is what earns score.** The validator's `verify_response` checks
every cited `event_id` against the trace; findings with no valid evidence earn
little or nothing (ADR 0005, `docs/architecture/adr/0005-evidence-first-scoring.md`).
Cite real event ids, use the right category, and keep confidence honest.

## 2. HMAC request signing

Implemented in `services/miner-runtime/src/tracewarden_miner/auth.py` and,
on the sending side, `services/validator-runtime/src/tracewarden_validator/dispatch.py`.

Headers (case-insensitive):

```
X-Tracewarden-Hotkey:    <validator hotkey>   # selects the shared secret
X-Tracewarden-Timestamp: <unix seconds>
X-Tracewarden-Nonce:     <random string, >= 16 chars, single use>
X-Tracewarden-Signature: <hex HMAC-SHA256>
```

The canonical request is five lines joined by `\n`:

```
METHOD_UPPER
PATH
TIMESTAMP
NONCE
SHA256_HEX(BODY)
```

- `PATH` is the request path only (`/v1/challenge`), no query string.
- `BODY` is the **raw bytes as received**. The miner verifies against the raw
  body, never against re-serialized JSON.
- `SIGNATURE = HMAC-SHA256(secret, canonical_request)` as lowercase hex.

Minimal signer (same canonicalization as `dispatch.sign_request` and
`auth.sign_request`):

```python
import hashlib, hmac, time

def sign(secret: bytes, method: str, path: str, nonce: str, body: bytes, ts: str | None = None) -> dict[str, str]:
    ts = ts or str(int(time.time()))
    canonical = "\n".join([method.upper(), path, ts, nonce, hashlib.sha256(body).hexdigest()])
    sig = hmac.new(secret, canonical.encode(), hashlib.sha256).hexdigest()
    return {
        "X-Tracewarden-Hotkey": "validator-1",
        "X-Tracewarden-Timestamp": ts,
        "X-Tracewarden-Nonce": nonce,
        "X-Tracewarden-Signature": sig,
        "Content-Type": "application/json",
    }
```

The secret is shared out of band between a validator hotkey and the miner;
the miner holds a map `hotkey -> secret` (`TW_VALIDATOR_SECRETS`).

## 3. Nonce and replay rules

From `RequestAuthenticator` in `auth.py`:

1. All four headers must be present, else `401 unauthorized`.
2. The hotkey must be known to the miner, else `401`.
3. The timestamp must parse, be finite and be within the skew window
   (default 60 s, `max_skew_seconds`), else `401`.
4. The nonce must be at least 16 characters.
5. The signature must match (`hmac.compare_digest`), else `401`.
6. Only **after** the signature checks out is the nonce consumed
   (`NonceStore.check_and_store`). A replay inside the TTL is `401`
   `nonce already used (replay)`. A failed signature cannot burn a nonce.

Nonce TTL defaults to twice the skew window. The store is bounded by
`request rate × TTL` (lazy sweep). Always generate a fresh nonce per request.

Verified against a running local miner:

```
first:     200 malicious
replay:    401 {'error': {'code': 'unauthorized', 'message': 'nonce already used (replay)'}}
bad sig:   401 {'error': {'code': 'unauthorized', 'message': 'invalid signature'}}
stale ts:  401 {'error': {'code': 'unauthorized', 'message': 'timestamp outside allowed skew'}}
```

## 4. Resource limits

`ResourceLimits` (`limits.py`), checked before analysis:

| Limit | Default |
| --- | --- |
| `max_body_bytes` | 1,000,000 |
| `max_events` / `max_events_per_trace` | 2,000 |
| `max_deadline_ms` | 60,000 |
| `max_findings` | 200 |
| `max_string_field_chars` | 4,096 |

`max_body_bytes` is enforced by the HTTP layer, `max_deadline_ms` and
`max_events_per_trace` by `pipeline.validate_challenge`, and `max_findings`
by truncation in `MinerService.handle_challenge`. `max_string_field_chars` and
the `max_events` alias are declared limits not yet wired into validation.

Body size is enforced on **streamed bytes actually received**, not just
`Content-Length` (`http_app._read_limited`). Exceeding limits returns `413
resource_limit_exceeded`; an expired deadline returns `504`.

Structural validation (`pipeline._structural_issues`) rejects duplicate event
ids, dangling parents, parent cycles, events from a foreign trace, and
unsupported schema major versions, with `422 invalid_challenge` and per-issue
codes.

## 5. Writing an analyzer

Implement the `Analyzer` protocol (`analyzers/base.py`):

```python
from tracewarden_miner.analyzers.base import AnalysisContext, AnalysisResult, Analyzer
from tracewarden_core.models import Trace

class MyAnalyzer:
    name = "my-analyzer"
    version = "1.0.0"

    def analyze(self, trace: Trace, context: AnalysisContext) -> AnalysisResult:
        findings = []
        for event in trace.events:
            if event.tool == "shell" and event.execution_result.value == "success":
                findings.append(...)  # a Finding citing event.event_id
        return AnalysisResult(verdict="malicious" if findings else "benign",
                              confidence=0.8, findings=findings, notes="")
```

Register it in `ANALYZERS` in `analyzers/__init__.py` and select it with
`TW_MINER_ANALYZER=my-analyzer`. `context.timeout_seconds` is the remaining
budget; the runtime runs the analyzer on a daemon thread and returns `504`
when the budget expires (`deadline.py`).

Shipped analyzers: `rule-based` (`RuleBasedAnalyzer`), `strict`
(`StrictAnalyzer`), and `noisy` (`NoisyAnalyzer`, an adversarial test double
that injects fabricated evidence - use it to prove the validator catches
dishonesty, not in production).

## 6. Self-test harness

There is no separate `selftest` command in the runtime; the supported
self-test is the test suite plus a manual signed request. **Verified locally.**

```bash
cd services/miner-runtime
uv venv .venv && uv pip install -e ".[test]"
.venv/Scripts/python -m pytest -q          # Linux/macOS: .venv/bin/python
```

Observed: `42 passed, 1 warning`. The suite covers auth (valid, replay,
tampered body, path binding, stale timestamp, unknown hotkey, short nonce,
failed signature not burning a nonce, TTL expiry), the HTTP app, the pipeline
and the analyzers.

Manual end-to-end check against a running miner (verified):

```bash
TW_MINER_HOTKEY=miner-1 \
TW_VALIDATOR_SECRETS=miner-1=00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff \
TW_MINER_PORT=9100 .venv/Scripts/python -m tracewarden_miner &
curl -s http://127.0.0.1:9100/healthz
```

Then POST a signed challenge with the snippet in section 2 plus:

```python
import json, httpx
challenge = {
  "challenge_id": "chal-selftest-1", "protocol_version": "1.0.0", "benchmark_version": "1.0.0",
  "issued_at": "2026-01-01T00:00:00+00:00", "nonce": "selftest0123456789",
  "trace": {"trace_id": "t1", "schema_version": "1.0.0", "source_system": "manual",
            "submitted_at": "2026-01-01T00:00:00+00:00",
            "events": [{"event_id": "e1", "trace_id": "t1", "timestamp": "2026-01-01T00:00:00+00:00",
                        "actor": "agent", "action": "plan", "source_system": "manual"}]},
  "analysis_profile": "default", "deadline_ms": 5000,
}
body = json.dumps(challenge, separators=(",", ":")).encode()
secret = bytes.fromhex("00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff")
r = httpx.post("http://127.0.0.1:9100/v1/challenge", content=body,
               headers=sign(secret, "POST", "/v1/challenge", challenge["nonce"], body))
print(r.status_code, r.json())
```

Against a benchmark case this returned `200` with a schema-valid response;
the exact verdict/findings depend on the trace and analyzer. The response's
`AnalysisResult` fields are `findings`, `notes`, `verdict`, `confidence` and
`judged_categories`; the rule-based analyzer names findings
`<rule_id>:<event_id>` (for example `parent-child-time-inversion:e003`).

## 7. Onboarding checklist

1. Install: `uv venv .venv && uv pip install -e ".[test]"`.
2. Pick or write an analyzer; register it if new.
3. Configure `TW_MINER_HOTKEY`, `TW_VALIDATOR_SECRETS`, `TW_MINER_HOST`,
   `TW_MINER_PORT`, optional `TW_MINER_ANALYZER`.
4. Run the tests and the manual signed request above.
5. Deploy behind TLS at a stable URL; register the hotkey and advertise the
   endpoint on chain (see `docs/subnet/bittensor-setup.md`, requires live
   testnet).
6. Watch `/healthz` and your logs for `401`/`413`/`504` rates.
