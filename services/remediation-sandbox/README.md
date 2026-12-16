# tracewarden-remediation-sandbox

Isolated replay of proposed remediations (Intelligence, P5-17..P5-23). It
answers one question safely: *given this trace and this proposed fix, would
the unsafe behaviour have been contained without breaking legitimate work?*

Nothing in this service executes trace content. Replay is pure simulation;
the only process runner is for operator-supplied, trusted helper programs.

## Layout

| Module | Purpose |
|--------|---------|
| `sandbox/runner.py` | `SandboxRunner` protocol; `SubprocessSandbox` (temp dir, scrubbed env, wall-clock timeout, output cap, injected network guard); `ContainerSandbox` (Docker: `--network none` unless guard allows, memory/CPU/PID ceilings, read-only rootfs, bind-mounted workdir; fails loudly without Docker) |
| `policy.py` | `Policy`/`PolicyRule`/`Effect` and `SimulatedCall` |
| `replay/interpreter.py` | `TraceInterpreter`: deterministic, pure simulation of tool calls against a policy |
| `replay/engine.py` | `RemediationPlan` → before/after replay → `EffectMetrics` |
| `actions/library.py` | 10 remediation kinds as policy transforms |
| `actions/guardrail.py` | production isolation assertion |
| `policies.py` + `policy_library/*.json` | versioned Policy Library |
| `store.py` | SQLAlchemy/SQLite persistence of plans, replays, verification history |
| `app.py` | FastAPI endpoints for the Remediation UI |

## Remediation kinds

`permission_restriction`, `policy_modification`, `input_validation`,
`output_sanitization`, `tool_isolation`, `execution_cancellation`,
`human_approval`, `resource_restriction`, `credential_rotation`,
`workflow_containment` — each transforms the policy, then the same trace is
replayed under baseline and remediated policies.

## Effect metrics

`unsafe_before`, `unsafe_after`, `legitimate_before`, `legitimate_after`,
`legitimate_blocked`, `cancelled_calls`, plus derived `unsafe_reduction` and
`legitimate_preserved_rate`. `passed` requires `unsafe_after == 0`.

## Production guardrail

Every plan names a `target_environment` and `target_system`. A hard assertion
(refused at plan creation *and* again at replay time) rejects anything that is
not the sandbox, or that names a production system, with
`ProductionTargetError`. Tests prove `production`, `prod`, `live`, and
production-named systems are rejected.

## API

```bash
uv sync --extra test
uv run uvicorn tracewarden_sandbox.app:app --port 8092
```

- `POST /api/v1/plans`, `GET /api/v1/plans`
- `POST /api/v1/replays` → `ReplayResult` (persists plan, replay, verification)
- `GET /api/v1/replays/{replay_id}`, `GET /api/v1/replays?plan_id=`
- `GET /api/v1/verifications?replay_id=`
- `GET /api/v1/policies`, `GET /health`

A production-targeted plan returns **403**.

## CLI

```bash
uv run tracewarden-sandbox policies
uv run tracewarden-sandbox replay --trace trace.json --plan plan.json --pretty
```

Exit code 0 when the replay passes, 1 otherwise.

## Tests

```bash
uv run pytest
```

## Acceptance criteria (verified by `pytest`, 64 tests)

- A replay is deterministic: the same trace and plan produce the same
  `EffectMetrics`.
- `passed` requires `unsafe_after == 0`; a plan that leaves unsafe calls is
  reported as failed, not rounded up.
- Plans targeting `production`, `prod`, `live` or a production-named system
  are refused at creation and again at replay (`403` from the API).
- `ContainerSandbox` refuses with a clear message when Docker is absent
  instead of pretending to isolate. Verified end-to-end against a local
  `python:3.12-alpine` image (2026-12-16); the default `python:3.13-slim`
  pull was unreachable from that environment (registry DNS timeout).
- Persisted plans, replays and verifications are readable through the API
  endpoints listed above.
