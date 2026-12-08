"""Chain adapter boundary.

TRACEWARDEN runs on Bittensor (netuid configurable). This package exposes a
narrow protocol every validator depends on and three implementations:

* :class:`LocalChainClient` - deterministic, in-memory; tests and local runs.
* :class:`BittensorChainClient` - the real SDK client. Read-only calls work
  against any reachable subtensor endpoint; writes need a funded wallet.
* writes without a wallet raise instead of pretending to succeed.

No chain data (uids, stakes, block numbers) is ever fabricated.
"""

from tracewarden_validator.chain.bittensor_client import (
    BittensorChainClient,
    BittensorChainError,
    WalletUnavailable,
)
from tracewarden_validator.chain.client import (
    ChainClient,
    ChallengeRotation,
    MetagraphSnapshot,
    MinerEndpoint,
    RegistrationInfo,
    WeightSubmission,
)
from tracewarden_validator.chain.gamma_client import (
    GammaChainError,
    GammaDeposit,
    GammaDisabled,
    GammaServiceClient,
    MintQuote,
)
from tracewarden_validator.chain.local import LocalChainClient

__all__ = [
    "BittensorChainClient",
    "BittensorChainError",
    "ChainClient",
    "ChallengeRotation",
    "GammaChainError",
    "GammaDeposit",
    "GammaDisabled",
    "GammaServiceClient",
    "LocalChainClient",
    "MintQuote",
    "MetagraphSnapshot",
    "MinerEndpoint",
    "RegistrationInfo",
    "WalletUnavailable",
    "WeightSubmission",
]
