"""TRACEWARDEN subnet miner runtime."""

from tracewarden_miner.errors import (
    AnalysisTimeout,
    AuthError,
    ChallengeValidationError,
    DeadlineExceeded,
    LimitExceeded,
    MinerError,
)
from tracewarden_miner.service import MinerService

__all__ = [
    "AnalysisTimeout",
    "AuthError",
    "ChallengeValidationError",
    "DeadlineExceeded",
    "LimitExceeded",
    "MinerError",
    "MinerService",
    "PROTOCOL_VERSION",
]

# Mirrors PROTOCOL_VERSION in @tracewarden/shared-types.
PROTOCOL_VERSION = "1.0.0"
