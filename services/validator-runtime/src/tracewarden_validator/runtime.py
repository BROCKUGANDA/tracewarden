"""Validator loop: dispatch → evaluate → aggregate → normalize → submit.

The loop is transport-agnostic: pass a dispatcher (real HTTP or a fake
fleet in tests) and any ChainClient (LocalChainClient here, Bittensor
adapter in production).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from tracewarden_core.weights import normalize_weights

from tracewarden_validator.challenge import BenchmarkCase, IssuedChallenge, issue_challenge
from tracewarden_validator.chain.client import ChainClient
from tracewarden_validator.classification import dispatch_allowed, trace_max_classification
from tracewarden_validator.config import ValidatorConfig
from tracewarden_validator.dispatch import ChallengeDispatcher, DispatchOutcome, DispatchTarget
from tracewarden_validator.evaluation import Evaluation, ResponseEvaluator, SeenResponses
from tracewarden_validator.records import RecordStore, WeightSubmissionRecord
from tracewarden_validator.remediation import ReplayRemediationEvaluator, RemediationEvaluator


@dataclass
class RoundResult:
    rotation_id: str
    issued: IssuedChallenge
    outcomes: list[DispatchOutcome] = field(default_factory=list)
    evaluations: list[Evaluation] = field(default_factory=list)
    #: Set when the classification ceiling holds the trace back from miners.
    skipped_reason: str | None = None

    def valid_records(self):
        return [e.record for e in self.evaluations if e.valid and e.record is not None]


@dataclass
class AggregateScore:
    hotkey: str
    mean_composite: float
    evaluations: int
    suspicion_flags: tuple[str, ...]
    effective_score: float


@dataclass
class ValidatorRuntime:
    config: ValidatorConfig
    chain: ChainClient
    dispatcher: ChallengeDispatcher
    secrets: dict[str, bytes]
    remediation: RemediationEvaluator = field(default_factory=ReplayRemediationEvaluator)
    store: RecordStore | None = None
    seen: SeenResponses = field(default_factory=SeenResponses)

    def __post_init__(self) -> None:
        # Sign dispatches as this validator, not as the target miner: miners
        # key their secret registry by validator hotkey.
        if not self.dispatcher.signer_hotkey:
            self.dispatcher.signer_hotkey = self.config.validator_hotkey

    async def run_round(self, case: BenchmarkCase) -> RoundResult:
        snapshot = self.chain.metagraph(self.config.netuid)
        rotation = self.chain.challenge_rotation(self.config.netuid)
        issued = issue_challenge(
            case,
            deadline_ms=self.config.challenge_deadline_ms,
            rotation_id=rotation.rotation_id,
        )
        result = RoundResult(rotation_id=rotation.rotation_id, issued=issued)

        # Data-minimization ceiling: traces more sensitive than the configured
        # ceiling are held for private processing instead of being dispatched
        # to miners. Permissive for synthetic/local benchmarks; tightened to
        # ``confidential`` for an open subnet handling real customer content.
        if not dispatch_allowed(case.trace, self.config.dispatch_max_classification):
            result.skipped_reason = (
                f"trace classification {trace_max_classification(case.trace)!r} exceeds "
                f"dispatch ceiling {self.config.dispatch_max_classification!r}; "
                "held for private processing"
            )
            return result

        # Every metagraph miner is a target. Miners with a shared secret use
        # HMAC; the rest rely on the dispatcher's http_auth signer (and fail
        # with an explicit "no credentials" outcome when neither is set,
        # instead of being silently skipped).
        targets = [
            DispatchTarget(hotkey=m.hotkey, base_url=m.base_url, secret=self.secrets.get(m.hotkey))
            for m in snapshot.miners
        ]
        if not targets:
            return result

        result.outcomes = await self.dispatcher.dispatch(
            targets,
            issued.payload,
            issued.nonce,
            max_response_bytes=self.config.max_response_bytes,
        )

        evaluator = ResponseEvaluator(
            self.config.weights,
            self.remediation,
            scoring_version=self.config.scoring_version,
            benchmark_version=case.benchmark_version,
            seen=self.seen,
            suspicion_penalty=self.config.suspicion_penalty,
        )
        for outcome in result.outcomes:
            evaluation = evaluator.evaluate(issued, outcome)
            result.evaluations.append(evaluation)
            if self.store is not None and evaluation.record is not None:
                self.store.add_evaluation(evaluation.record)
        return result

    def aggregate(self, rounds: list[RoundResult]) -> list[AggregateScore]:
        by_miner: dict[str, list] = {}
        flags: dict[str, set[str]] = {}
        for rnd in rounds:
            for record in rnd.valid_records():
                by_miner.setdefault(record.miner_hotkey, []).append(record.composite)
                flags.setdefault(record.miner_hotkey, set()).update(record.suspicion_flags)
        aggregates = []
        for hotkey in sorted(by_miner):
            scores = by_miner[hotkey]
            mean = sum(scores) / len(scores)
            miner_flags = tuple(sorted(flags[hotkey]))
            # Suspicion penalty is applied ONCE, in ResponseEvaluator
            # (record.composite already includes it); do not multiply again.
            aggregates.append(
                AggregateScore(
                    hotkey=hotkey,
                    mean_composite=round(mean, 6),
                    evaluations=len(scores),
                    suspicion_flags=miner_flags,
                    effective_score=round(mean, 6),
                )
            )
        return aggregates

    def prepare_weights(self, aggregates: list[AggregateScore]) -> dict[str, int]:
        scores = {a.hotkey: a.effective_score for a in aggregates}
        return normalize_weights(scores)

    def submit_weights(self, aggregates: list[AggregateScore]) -> WeightSubmissionRecord | None:
        """Submit normalized weights, respecting the chain's tempo interval."""
        weights = self.prepare_weights(aggregates)
        if not weights:
            return None
        last = self.chain.last_weight_submission(self.config.netuid)
        snapshot_block = self.chain.metagraph(self.config.netuid).block
        if (
            last is not None
            and last.block is not None
            and snapshot_block - last.block < self.config.min_weight_submission_interval_blocks
        ):
            return None
        submission = self.chain.submit_weights(self.config.netuid, weights)
        record = WeightSubmissionRecord(
            submission_id=f"wsub-{uuid.uuid4().hex[:20]}",
            netuid=self.config.netuid,
            weights=submission.weights,
            submitted_at=submission.submitted_at or datetime.now(timezone.utc),
            block=submission.block,
            tx_hash=submission.tx_hash,
            scoring_version=self.config.scoring_version,
            benchmark_version=self.config.benchmark_version,
            participating_miners=tuple(sorted(a.hotkey for a in aggregates if a.effective_score > 0)),
        )
        if self.store is not None:
            self.store.add_weight_submission(record)
        return record
