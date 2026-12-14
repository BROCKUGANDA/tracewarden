"""Saturation and recovery for bounded analysis work (R-16).

The runtime cannot safely kill a timed-out analyzer thread, so it bounds
outstanding work with a semaphore held until the in-flight worker actually
exits. New work against a full slot gets an explicit overload outcome
instead of queueing unbounded; once the abandoned work finishes, the slot
is released and the service recovers.
"""

from __future__ import annotations

import threading

import pytest

from tracewarden_miner.deadline import run_with_deadline
from tracewarden_miner.errors import AnalysisCapacityExceeded


def test_full_slot_is_explicit_overload_then_recovers() -> None:
    capacity = threading.BoundedSemaphore(1)
    started = threading.Event()
    release_worker = threading.Event()

    def slow_analysis(_remaining: float) -> str:
        started.set()
        release_worker.wait(timeout=5)
        return "ok"

    # Hold the only analysis slot with one in-flight call.
    holder = threading.Thread(
        target=lambda: run_with_deadline(slow_analysis, 10.0, capacity=capacity),
        daemon=True,
    )
    holder.start()
    assert started.wait(timeout=2)

    # The slot is occupied: a non-blocking probe fails and a new analysis is
    # rejected with the explicit overload error (mapped to 429 + Retry-After).
    assert capacity.acquire(blocking=False) is False
    with pytest.raises(AnalysisCapacityExceeded):
        run_with_deadline(lambda _r: "new-work", 10.0, capacity=capacity)

    # Recovery: when the (possibly timed-out) worker exits, it releases the
    # slot and a subsequent call can acquire it again.
    release_worker.set()
    holder.join(timeout=5)
    assert not holder.is_alive()

    assert capacity.acquire(blocking=False) is True
    capacity.release()
