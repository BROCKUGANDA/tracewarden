"""Retry policy: exponential backoff with jitter and Retry-After support."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone


@dataclass(frozen=True)
class RetryOptions:
    """Retry policy shared by the sync and async clients.

    ``max_attempts`` counts the first try, so ``1`` disables retrying.
    """

    max_attempts: int = 3
    base_delay_s: float = 0.25
    max_delay_s: float = 5.0
    factor: float = 2.0
    jitter: float = 0.2
    retryable_statuses: frozenset[int] = field(
        default_factory=lambda: frozenset({408, 429, 500, 502, 503, 504})
    )

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if self.base_delay_s < 0 or self.max_delay_s < 0:
            raise ValueError("delays must be non-negative")
        if not 0.0 <= self.jitter < 1.0:
            raise ValueError("jitter must be in [0, 1)")


def backoff_delay(attempt: int, opts: RetryOptions, rng: Callable[[], float] = random.random) -> float:
    """Delay in seconds before retry number ``attempt`` (1-based).

    Grows as ``base * factor ** (attempt-1)``, capped at ``max_delay_s`` and
    spread by symmetric jitter so many clients do not retry in lockstep.
    """
    raw = opts.base_delay_s * (opts.factor ** max(0, attempt - 1))
    capped = min(raw, opts.max_delay_s)
    spread = capped * opts.jitter
    return max(0.0, capped - spread + rng() * spread * 2)


def parse_retry_after(value: str | None, now: datetime | None = None) -> float | None:
    """Parse a ``Retry-After`` header (delta-seconds or HTTP date) to seconds."""
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    try:
        seconds = float(value)
    except ValueError:
        try:
            when = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
        if when is None:
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        current = now or datetime.now(timezone.utc)
        return max(0.0, (when - current).total_seconds())
    if seconds != seconds or seconds < 0:  # NaN or negative
        return None
    return seconds
