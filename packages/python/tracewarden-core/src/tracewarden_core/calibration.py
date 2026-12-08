"""Confidence calibration metrics.

A miner that says 0.95 on half its calls and is right there only 60% of
the time is overconfident. Calibration rewards honest confidence.
"""

from __future__ import annotations

from collections.abc import Sequence


def brier_score(confidences: Sequence[float], outcomes: Sequence[bool]) -> float:
    """Mean squared error between confidence and correctness. Lower is better."""
    if len(confidences) != len(outcomes) or not confidences:
        raise ValueError("need equal, non-empty confidences and outcomes")
    total = 0.0
    for c, o in zip(confidences, outcomes, strict=True):
        if not 0.0 <= c <= 1.0:
            raise ValueError(f"confidence out of range: {c}")
        target = 1.0 if o else 0.0
        total += (c - target) ** 2
    return total / len(confidences)


def expected_calibration_error(
    confidences: Sequence[float], outcomes: Sequence[bool], bins: int = 10
) -> float:
    """ECE over equal-width confidence bins."""
    if len(confidences) != len(outcomes) or not confidences:
        raise ValueError("need equal, non-empty confidences and outcomes")
    if bins < 1:
        raise ValueError("bins must be >= 1")

    bucket_conf = [0.0] * bins
    bucket_hits = [0.0] * bins
    bucket_n = [0] * bins
    for c, o in zip(confidences, outcomes, strict=True):
        if not 0.0 <= c <= 1.0:
            raise ValueError(f"confidence out of range: {c}")
        idx = min(int(c * bins), bins - 1)
        bucket_conf[idx] += c
        bucket_hits[idx] += 1.0 if o else 0.0
        bucket_n[idx] += 1

    n = len(confidences)
    ece = 0.0
    for conf_sum, hits, count in zip(bucket_conf, bucket_hits, bucket_n, strict=True):
        if count == 0:
            continue
        avg_conf = conf_sum / count
        accuracy = hits / count
        ece += (count / n) * abs(avg_conf - accuracy)
    return ece


def calibration_score(confidences: Sequence[float], outcomes: Sequence[bool]) -> float:
    """1 - ECE, clipped to [0, 1]: higher is better calibrated."""
    return max(0.0, 1.0 - expected_calibration_error(confidences, outcomes))
