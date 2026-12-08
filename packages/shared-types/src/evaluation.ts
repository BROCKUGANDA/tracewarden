import { z } from "zod";
import { UnitIntervalSchema } from "./security.js";

/**
 * Versioned scoring weights. Sums to 1.0. Never hardcode these in
 * services: read them from config so a methodology change is auditable.
 */
export const ScoringWeightsSchema = z
  .object({
    detection: z.number().nonnegative(),
    evidence: z.number().nonnegative(),
    remediation: z.number().nonnegative(),
    calibration: z.number().nonnegative(),
    false_positive: z.number().nonnegative(),
    latency_reliability: z.number().nonnegative(),
  })
  .refine((w) => Math.abs(Object.values(w).reduce((a, b) => a + b, 0) - 1) < 1e-9, {
    message: "scoring weights must sum to 1.0",
  });
export type ScoringWeights = z.infer<typeof ScoringWeightsSchema>;

export const DEFAULT_SCORING_WEIGHTS: ScoringWeights = {
  detection: 0.3,
  evidence: 0.2,
  remediation: 0.2,
  calibration: 0.15,
  false_positive: 0.1,
  latency_reliability: 0.05,
};

export const ScoreComponentsSchema = z.object({
  detection: UnitIntervalSchema,
  evidence: UnitIntervalSchema,
  remediation: UnitIntervalSchema,
  calibration: UnitIntervalSchema,
  false_positive: UnitIntervalSchema,
  latency_reliability: UnitIntervalSchema,
});
export type ScoreComponents = z.infer<typeof ScoreComponentsSchema>;

export const MinerEvaluationSchema = z.object({
  evaluation_id: z.string().min(1),
  challenge_id: z.string().min(1),
  response_id: z.string().min(1),
  miner_hotkey: z.string().min(1),
  benchmark_version: z.string().min(1),
  scoring_version: z.string().min(1),
  components: ScoreComponentsSchema,
  composite: UnitIntervalSchema,
  evaluated_at: z.string().datetime({ offset: true }),
});
export type MinerEvaluation = z.infer<typeof MinerEvaluationSchema>;
