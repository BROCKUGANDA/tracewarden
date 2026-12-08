"""Local analysis backend built on tracewarden-core's evidence verifier."""

from __future__ import annotations

from tracewarden_core import MinerResponse, Trace, verify_response

from tracewarden_api.analysis.backend import AnalysisOutcome, FindingOutcome


class LocalCoreBackend:
    name = "local-core"

    def analyze(self, trace: Trace, response: MinerResponse) -> AnalysisOutcome:
        verification = verify_response(response, trace)
        findings = [
            FindingOutcome(
                finding_id=f.finding_id,
                status=f.status.value,
                valid_refs=f.valid_refs,
                missing_refs=list(f.missing_refs),
                contradictory_refs=list(f.contradictory_refs),
                reasons=list(f.reasons),
                credit=f.credit,
            )
            for f in verification.findings
        ]
        return AnalysisOutcome(
            response_id=verification.response_id,
            backend=self.name,
            score=verification.score,
            all_verified=verification.all_verified,
            findings=findings,
        )
