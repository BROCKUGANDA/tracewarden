"""Typed errors for the miner runtime, each mapped to an HTTP status."""

from __future__ import annotations

from dataclasses import dataclass


class MinerError(Exception):
    """Base class: carries an HTTP status and a machine-readable code."""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code

    def to_payload(self) -> dict[str, object]:
        return {"error": {"code": self.code, "message": self.message}}


class AuthError(MinerError):
    status_code = 401
    code = "unauthorized"


@dataclass
class ValidationIssue:
    code: str
    message: str
    event_id: str | None = None

    def to_dict(self) -> dict[str, str]:
        out = {"code": self.code, "message": self.message}
        if self.event_id is not None:
            out["event_id"] = self.event_id
        return out


class ChallengeValidationError(MinerError):
    status_code = 422
    code = "invalid_challenge"

    def __init__(self, message: str, *, issues: list[ValidationIssue] | None = None) -> None:
        super().__init__(message)
        self.issues: list[ValidationIssue] = issues or []

    def to_payload(self) -> dict[str, object]:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "issues": [i.to_dict() for i in self.issues],
            }
        }


class LimitExceeded(MinerError):
    status_code = 413
    code = "resource_limit_exceeded"


class DeadlineExceeded(MinerError):
    status_code = 504
    code = "deadline_exceeded"


class AnalysisTimeout(MinerError):
    status_code = 504
    code = "analysis_timeout"


class AnalysisCapacityExceeded(MinerError):
    status_code = 503
    code = "analysis_capacity_exceeded"
