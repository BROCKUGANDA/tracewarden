"""Durable records: evaluations and weight submissions.

Field names mirror MinerEvaluation in @tracewarden/shared-types where the
concept exists; extra fields (suspicion flags, component breakdown) are
for auditability.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from tracewarden_core.models import ScoreComponents


@dataclass(frozen=True)
class MinerEvaluationRecord:
    evaluation_id: str
    challenge_id: str
    response_id: str
    miner_hotkey: str
    benchmark_version: str
    scoring_version: str
    components: ScoreComponents
    composite: float
    evaluated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    suspicion_flags: tuple[str, ...] = ()
    #: Per-finding evidence maturity + reasons (auditability); JSONL-safe.
    evidence: tuple[dict[str, object], ...] = ()

    def to_dict(self) -> dict[str, object]:
        d = asdict(self)
        d["components"] = self.components.model_dump()
        d["evaluated_at"] = self.evaluated_at.isoformat()
        d["suspicion_flags"] = list(self.suspicion_flags)
        d["evidence"] = [dict(item) for item in self.evidence]
        return d


@dataclass(frozen=True)
class WeightSubmissionRecord:
    submission_id: str
    netuid: int
    weights: dict[str, int]
    submitted_at: datetime
    block: int | None
    tx_hash: str | None
    scoring_version: str
    benchmark_version: str
    participating_miners: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        d = asdict(self)
        d["submitted_at"] = self.submitted_at.isoformat()
        d["participating_miners"] = list(self.participating_miners)
        return d


class RecordStore:
    """Append-only JSONL record store (one file per record type)."""

    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def _append(self, name: str, record: dict[str, object]) -> None:
        path = self.directory / name
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, sort_keys=True) + "\n")

    def _read(self, name: str) -> list[dict[str, object]]:
        path = self.directory / name
        if not path.exists():
            return []
        with path.open(encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def add_evaluation(self, record: MinerEvaluationRecord) -> None:
        self._append("evaluations.jsonl", record.to_dict())

    def add_weight_submission(self, record: WeightSubmissionRecord) -> None:
        self._append("weight_submissions.jsonl", record.to_dict())

    def evaluations(self) -> list[dict[str, object]]:
        return self._read("evaluations.jsonl")

    def weight_submissions(self) -> list[dict[str, object]]:
        return self._read("weight_submissions.jsonl")
