"""Whole-response checks: duplicate findings and provenance tracking."""

from __future__ import annotations

from tracewarden_core.evidence_checks.base import CheckContext, CheckResult, IssueCode


def finding_fingerprint(ctx: CheckContext) -> tuple[str, str, frozenset[str]]:
    """Identity of a finding's *claim*: category + severity + cited events."""
    finding = ctx.finding
    return (finding.category, finding.severity, frozenset(r.event_id for r in finding.evidence))


class DuplicateFindingCheck:
    id = "duplicate_finding"
    version = "1.0.0"
    description = "A response must not restate the same claim (category, severity, evidence) under a new id."
    weight = 1.0

    def run(self, ctx: CheckContext) -> CheckResult:
        result = CheckResult()
        duplicates = 0
        fingerprint = finding_fingerprint(ctx)
        for seen in ctx.seen:
            seen_ctx = CheckContext(trace=ctx.trace, response=ctx.response, finding=seen)
            if finding_fingerprint(seen_ctx) == fingerprint:
                duplicates += 1
                result.add(IssueCode.DUPLICATE_FINDING, f"finding {ctx.finding.finding_id!r} duplicates {seen.finding_id!r}")
        result.details = {"duplicates": duplicates}
        result.score = 0.0 if duplicates else 1.0
        return result


class ProvenanceCheck:
    id = "provenance"
    version = "1.0.0"
    description = "Records which miner, protocol/model and benchmark versions produced and judged the response."
    weight = 0.5

    def run(self, ctx: CheckContext) -> CheckResult:
        result = CheckResult()
        response = ctx.response
        missing: list[str] = []
        if not response.miner_hotkey:
            missing.append("miner_hotkey")
        if not response.protocol_version:
            missing.append("protocol_version")
        if not response.response_id:
            missing.append("response_id")
        for name in missing:
            result.add(IssueCode.PROVENANCE_MISSING, f"response is missing {name}")
        # Provenance is informational: it records the chain, it never rejects.
        result.details = {
            "miner_hotkey": response.miner_hotkey,
            "protocol_version": response.protocol_version,
            "response_id": response.response_id,
            "challenge_id": response.challenge_id,
            "missing": missing,
        }
        result.score = 1.0 if not missing else 0.5
        return result
