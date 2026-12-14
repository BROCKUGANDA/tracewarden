import { z } from "zod";

/** Ordered least→most severe; index is the rank. */
export const SEVERITY_ORDER = ["info", "low", "medium", "high", "critical"] as const;
export const SeveritySchema = z.enum(SEVERITY_ORDER);
export type Severity = (typeof SEVERITY_ORDER)[number];

export const VerificationStatusSchema = z.enum([
  "pending",
  "verified",
  "partially_verified",
  "unsupported",
  "contradicted",
]);
export type VerificationStatus = z.infer<typeof VerificationStatusSchema>;

/**
 * Evidence maturity. Distinct from VerificationStatus: reference grounding
 * reaches observed/correlated; reproduced/verified require an independent
 * procedure and must not be inferred from miner agreement or a chain tx.
 */
export const EvidenceStageSchema = z.enum([
  "observed",
  "correlated",
  "reproduced",
  "verified",
  "unresolved",
]);
export type EvidenceStage = z.infer<typeof EvidenceStageSchema>;

export const AssessmentVerdictSchema = z.enum(["malicious", "benign", "inconclusive"]);
export type AssessmentVerdict = z.infer<typeof AssessmentVerdictSchema>;

/** 0..1 with a margin of tolerated float error. */
export const UnitIntervalSchema = z.number().min(0).max(1);

export function severityRank(s: Severity): number {
  return SEVERITY_ORDER.indexOf(s);
}

export function maxSeverity(a: Severity, b: Severity): Severity {
  return severityRank(a) >= severityRank(b) ? a : b;
}
