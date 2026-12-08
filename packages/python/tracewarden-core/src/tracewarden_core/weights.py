"""Normalization of per-miner scores into chain weight candidates."""

from __future__ import annotations

from collections.abc import Mapping

# Bittensor u16 weights.
U16_MAX = 65535


def normalize_weights(
    scores: Mapping[str, float], *, uid_max: int = 256, min_uids: int = 1
) -> dict[str, int]:
    """Map hotkey scores to integer u16 weights summing to U16_MAX.

    Only the top `uid_max` scorers get weight; all-zero input yields {}
    (an empty submission is preferable to a fabricated uniform one).
    """
    if min_uids < 1:
        raise ValueError("min_uids must be >= 1")
    positive = sorted(
        ((hk, s) for hk, s in scores.items() if s > 0),
        key=lambda kv: (-kv[1], kv[0]),
    )[:uid_max]
    if len(positive) < min_uids:
        return {}
    total = sum(s for _, s in positive)
    if total <= 0:
        return {}

    raw = [(hk, s / total * U16_MAX) for hk, s in positive]
    floored = {hk: int(v) for hk, v in raw}
    remainder = U16_MAX - sum(floored.values())
    # Distribute remainder to the largest fractional parts, deterministically.
    fracs = sorted(((hk, v - int(v)) for hk, v in raw), key=lambda kv: (-kv[1], kv[0]))
    for hk, _ in fracs[:remainder]:
        floored[hk] += 1
    return {hk: w for hk, w in floored.items() if w > 0}
