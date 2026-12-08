# Remediation register

Tracked follow-ups from [`security-review.md`](security-review.md). This
register is maintained by hand; an item is only `Closed` with the evidence
named (test, commit or code path).

Status values: **Open** (not fixed), **In progress**, **Accepted** (risk
accepted, with rationale), **Closed** (fixed, evidence recorded).

| Id | Review | Severity | Status | Item | Evidence of fix |
| --- | --- | --- | --- | --- | --- |
| R-1 | SR-1 | medium | Open | Enforce `ApiCredential.scopes` in authorization (a `require_scope` dependency beside `require_role`) | - |
| R-2 | SR-2 | medium | Open | API request-body cap and per-tenant rate limiting (proxy/ingress or in-process) | - |
| R-3 | SR-3 | medium | Open | Production `WebhookTransport` + scheduler that calls `attempt_delivery` for due deliveries | - |
| R-4 | SR-4 | medium | Open | Deprecate the legacy `/webhooks` subscription API in favour of signed commercial endpoints; SSRF allow-list if kept | - |
| R-5 | SR-5 | low | Open | Align compose miner environment with the runtime (`TW_MINER_HOTKEY`, `TW_VALIDATOR_SECRETS`, `TW_MINER_PORT`) | - |
| R-6 | SR-6 | low | Open | Drop the wallet directory mount from miner containers (the miner does not use wallets) | - |
| R-7 | SR-7 | low | Accepted | Keyed hash (HMAC + server pepper) for API keys instead of plain SHA-256 | Rationale: 256-bit random keys make preimage tables impractical; revisit before GA |
| R-8 | SR-8 | low | Open | Document/implement security response headers (HSTS, CSP for web, `X-Content-Type-Options`) at the API or ingress | - |
| R-9 | SR-9 | info | Accepted | Multi-replica miner nonce store: document that replicas sharing a hotkey need a shared nonce store or sticky routing | Rationale: single-replica deployment is the supported topology today |
| R-10 | §2 | info | Open | Harden tenant isolation with PostgreSQL row-level security or a session tenant filter | - |
| R-11 | §4 | medium | Open | Wire `routers/billing.py` into `API_ROUTERS` (billing and webhook endpoint management are unreachable until then) | - |
| R-12 | §5 | low | Open | Wire `max_string_field_chars` into miner challenge validation (or remove it) | - |

## How to use this register

- Add a row when a review item is accepted; never delete one - mark it closed.
- `Evidence of fix` names the test or code that proves closure, e.g.
  `services/api/tests/test_auth.py::test_scope_enforced`.
- Re-review severity when closing: exploitability may have changed.
