import { z } from "zod";
import { FindingSchema } from "./finding.js";
import { AssessmentVerdictSchema, UnitIntervalSchema } from "./security.js";

export const PROTOCOL_VERSION = "1.0.0";

/** A challenge a validator dispatches to a miner. */
export const ChallengeSchema = z.object({
  challenge_id: z.string().min(1),
  protocol_version: z.string().min(1),
  benchmark_version: z.string().min(1),
  issued_at: z.string().datetime({ offset: true }),
  nonce: z.string().min(16),
  trace: z.object({
    trace_id: z.string().min(1),
    schema_version: z.string(),
    source_system: z.string(),
    submitted_at: z.string().datetime({ offset: true }),
    events: z.array(z.record(z.string(), z.unknown())),
  }),
  analysis_profile: z.string().default("default"),
  deadline_ms: z.number().int().positive(),
});
export type Challenge = z.infer<typeof ChallengeSchema>;

export const MinerResponseSchema = z.object({
  response_id: z.string().min(1),
  challenge_id: z.string().min(1),
  protocol_version: z.string().min(1),
  miner_hotkey: z.string().min(1),
  responded_at: z.string().datetime({ offset: true }),
  latency_ms: z.number().int().nonnegative(),
  verdict: AssessmentVerdictSchema,
  overall_confidence: UnitIntervalSchema,
  findings: z.array(FindingSchema),
  notes: z.string().default(""),
});
export type MinerResponse = z.infer<typeof MinerResponseSchema>;
