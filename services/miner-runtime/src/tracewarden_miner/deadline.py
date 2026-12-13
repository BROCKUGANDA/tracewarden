"""Deadline enforcement for analysis.

Python threads cannot be killed on Windows, so the runtime runs the
analyzer on a daemon thread, waits at most the remaining budget, and gives
up on the result after that (the abandoned thread finishes in the
background but its output is discarded and it never blocks process exit).
"""

from __future__ import annotations

import queue
import threading
import time
from typing import Callable, Generic, TypeVar

from tracewarden_miner.errors import (
    AnalysisCapacityExceeded,
    AnalysisTimeout,
    DeadlineExceeded,
)

T = TypeVar("T")

#: Reserve part of the challenge deadline for response serialization.
SERIALIZATION_RESERVE_MS = 25


def remaining_budget_ms(deadline_ms: int, elapsed_ms: float) -> float:
    return deadline_ms - elapsed_ms - SERIALIZATION_RESERVE_MS


class _Outcome(Generic[T]):
    __slots__ = ("value", "error")

    def __init__(self, value: T | None = None, error: BaseException | None = None) -> None:
        self.value = value
        self.error = error


def run_with_deadline(
    fn: Callable[[float], T],
    timeout_seconds: float,
    *,
    capacity: threading.BoundedSemaphore | None = None,
) -> T:
    """Run under a deadline and retain capacity until timed-out work exits."""
    if timeout_seconds <= 0:
        raise DeadlineExceeded("no time left before deadline")
    if capacity is not None and not capacity.acquire(blocking=False):
        raise AnalysisCapacityExceeded("analysis capacity is full; retry later")
    started = time.monotonic()
    results: queue.Queue[_Outcome[T]] = queue.Queue(maxsize=1)

    def _target() -> None:
        try:
            try:
                outcome = _Outcome(value=fn(timeout_seconds))
            except BaseException as exc:  # surfaced on the waiting side
                outcome = _Outcome(error=exc)
        finally:
            if capacity is not None:
                capacity.release()
        results.put(outcome)

    worker = threading.Thread(target=_target, name="tracewarden-analyze", daemon=True)
    try:
        worker.start()
    except BaseException:
        if capacity is not None:
            capacity.release()
        raise
    try:
        outcome = results.get(timeout=timeout_seconds)
    except queue.Empty:
        raise AnalysisTimeout(
            f"analysis exceeded {timeout_seconds:.3f}s budget "
            f"(elapsed {time.monotonic() - started:.3f}s)"
        ) from None
    if outcome.error is not None:
        raise outcome.error
    return outcome.value  # type: ignore[return-value]
