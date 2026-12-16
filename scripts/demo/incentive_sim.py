"""Incentive concentration simulation (seeded, stdlib only).

Model (transparent by construction):
- N miners draw latent quality q ~ Beta(8, 3) from a seeded RNG.
- A fraction ``c`` of miners collude: they copy the best miner's response.
  Copying is detected by the validator's duplicate-response suspicion flag,
  which applies the shipped ``suspicion_penalty = 0.5`` multiplier once
  (see tracewarden_validator.evaluation.ResponseEvaluator).
- Effective score = q (honest) or leader_q * 0.5 (colluding, when the
  leader is honest; colluders copying a colluder get the same).
- Rewards are proportional to effective score (the pre-normalization
  weights the validator submits), so reward share = score / sum(scores).

Output: reward Gini and top-5 share per collusion fraction. This is a
sensitivity sweep over reward concentration under one stated detection
assumption — not a forecast of emissions, returns, or miner behaviour.
"""

from __future__ import annotations

import argparse
import random
from collections.abc import Sequence


def gini(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    n = len(ordered)
    total = sum(ordered)
    if total <= 0:
        return 0.0
    cumulative = sum((i + 1) * v for i, v in enumerate(ordered))
    return (2 * cumulative) / (n * total) - (n + 1) / n


def simulate(*, miners: int = 100, collusion: float, seed: int = 42, penalty: float = 0.5) -> tuple[float, float]:
    rng = random.Random(seed)
    qualities = [rng.betavariate(8, 3) for _ in range(miners)]
    leader_q = max(qualities)
    colluder_count = int(round(collusion * miners))
    scores: list[float] = []
    for i, q in enumerate(qualities):
        if i < colluder_count:
            scores.append(leader_q * penalty)
        else:
            scores.append(q)
    total = sum(scores) or 1.0
    shares = sorted((s / total for s in scores), reverse=True)
    return gini(shares), sum(shares[:5])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--miners", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)
    print(f"seed={args.seed} miners={args.miners} suspicion_penalty=0.5 (duplicate-response flag)")
    print("collusion_fraction  reward_gini  top5_share")
    for fraction in (0.0, 0.1, 0.3):
        g, top5 = simulate(miners=args.miners, collusion=fraction, seed=args.seed)
        print(f"{fraction:<19.1f} {g:<12.4f} {top5:.4f}")
    print("Model: colluders copy the leader and take the 0.5 suspicion penalty once.")
    print("This sweeps concentration only; it does not promise returns or predict emissions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
