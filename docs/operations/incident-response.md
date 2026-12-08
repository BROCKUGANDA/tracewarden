# Runbook: incident response

## Severity

| Sev | Definition                                              | Response        |
| --- | ------------------------------------------------------- | --------------- |
| SEV1 | Platform down, data loss, or active security breach      | Page on-call now |
| SEV2 | Major degradation (API errors > 5%, weights not set)    | Page on-call     |
| SEV3 | Minor degradation, single-tenant impact                  | Ticket, next business day |
| SEV4 | Cosmetic / no user impact                               | Backlog         |

## Lifecycle

1. **Detect** - alert, customer report, or on-call observation.
2. **Triage** - assign severity, name an incident commander (IC).
3. **Mitigate** - stop the bleeding (rollback, scale, feature-flag off,
   rotate a leaked key). Fixing the root cause comes later.
4. **Communicate** - status updates every 30 min for SEV1/SEV2.
5. **Resolve** - confirm metrics are healthy.
6. **Postmortem** - blameless, within 5 business days for SEV1/SEV2.

## Common scenarios

### API 5xx spike
- Check `kubectl -n tracewarden get pods` for crash loops.
- Check Postgres/Redis/ClickHouse health.
- Roll back the last deploy if it correlates.

### Miner responses dropped
- Confirm miners are reachable; check validator logs.
- Check that challenges are being dispatched (Redis queue depth).

### Weights not submitted
- Check validator wallet/hotkey mount and chain connectivity.
- Confirm the validator process is running; check for chain errors.
- Do **not** fabricate weights; an empty submission is preferable to a wrong
  one (`normalize_weights` returns `{}` on no signal).

### Suspected key compromise
- Rotate the affected key/wallet per the security owner's instructions.
- Follow `docs/security/security-policy.md` for disclosure.

## Comms template

```
[SEVx] <short title>
Status: Investigating | Mitigating | Monitoring | Resolved
Impact: <who/what>
Started: <time UTC>
Next update: <time UTC>
```
