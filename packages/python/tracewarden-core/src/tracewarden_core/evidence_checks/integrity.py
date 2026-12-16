"""Verify integrity hashes on evidence-cited events."""

from __future__ import annotations

from tracewarden_core.integrity import verify_event_integrity_hash
from tracewarden_core.evidence_checks.base import CheckContext, CheckResult, IssueCode


class EventIntegrityCheck:
    id = "event_integrity"
    version = "1.0.0"
    description = "Cited event hashes match canonical contents; missing hashes prevent full verification."
    weight = 2.0

    def run(self, ctx: CheckContext) -> CheckResult:
        result = CheckResult()
        events = ctx.events_by_id()
        cited = sorted({ref.event_id for ref in ctx.finding.evidence})
        valid = missing = invalid = 0
        for event_id in cited:
            event = events.get(event_id)
            if event is None:
                continue  # EventReferenceCheck reports unresolved references.
            if event.integrity_hash is None:
                missing += 1
                result.add(
                    IssueCode.INTEGRITY_HASH_MISSING,
                    f"event {event_id!r} has no integrity hash",
                    event_id,
                )
            elif not verify_event_integrity_hash(event):
                invalid += 1
                result.add(
                    IssueCode.INTEGRITY_HASH_INVALID,
                    f"event {event_id!r} integrity hash does not match its contents",
                    event_id,
                )
            else:
                valid += 1
        result.score = 0.0 if missing or invalid else 1.0
        result.details = {"cited": len(cited), "valid": valid, "missing": missing, "invalid": invalid}
        return result
