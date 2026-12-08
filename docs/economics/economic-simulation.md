# Economic simulation (sketch)

This is a small, illustrative model of how the scoring weights shape miner
incentives. It is a reasoning aid, not a prediction engine, and it uses no
real chain data.

## Model

Each miner chooses an *effort level* `e` that costs `c(e)` and yields
component scores `s_i(e)`. Its expected score is

```
S(e) = Σ_i w_i · s_i(e)          (composite_score)
profit(e) = S(e) · E - c(e)       (E = emission value per unit score)
```

A rational miner picks `e* = argmax profit(e)`.

## Qualitative shape

```
score
1.0 |                         __________ detection (saturates)
    |                    ____/
0.6 |              _____/        evidence (grows with rigor)
    |         ____/
0.3 |    ____/                   calibration (cheap to be honest)
    |  _/
0.0 +-------------------------------- effort →
      low        medium        high

cost
    |                    /
    |                 /
    |             /
    |       __/
    +-------------------------------- effort →
```

Key observations:

1. **Detection saturates early.** Once a miner finds the obvious issues,
   more effort adds little; the marginal reward falls.
2. **Evidence has the steepest slope in the middle.** Effort spent grounding
   findings in trace events is where score is most responsive, which is the
   point of the evidence-first design.
3. **Calibration is nearly free.** Honest confidence costs nothing and is
   rewarded, so a miner that skips it is leaving value on the table.

## Sensitivity to weights

With `w_detection = 0.30` and `w_evidence = 0.20`, a miner that finds
everything but cites nothing loses up to the evidence component entirely and
is capped near `1 - 0.20 = 0.80` of the composite, before contradiction
penalties. Raising `w_evidence` shifts `e*` toward more rigorous miners;
lowering it rewards fast, sloppy ones.

## Anti-gaming check

A spamming miner raising many false flags gains on `detection` recall but
loses `1 - FDR` on `false_positive`. For `w_fp = 0.10`, every 10% of FDR costs
up to `0.01` composite. Spam is only profitable if the detection gain exceeds
that; on realistic traces it does not.

## Limits

- Component interactions (calibration depends on the same confidence that
  drives detection) are ignored here.
- Emission value `E` is external and volatile; the model treats it as given.
- Real miner behavior is heterogeneous; this models one representative
  rational miner.

Calibrating this sketch against recorded evaluations is future work.
