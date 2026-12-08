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
