import { z } from "zod";
import { SeveritySchema, UnitIntervalSchema, VerificationStatusSchema } from "./security.js";

export const EvidenceRefSchema = z.object({
  event_id: z.string().min(1),
  relationship: z.string().min(1),
  supporting: z.boolean(),
});
export type EvidenceRef = z.infer<typeof EvidenceRefSchema>;

export const FindingSchema = z.object({
  finding_id: z.string().min(1),
  category: z.string().min(1),
  severity: SeveritySchema,
  confidence: UnitIntervalSchema,
  evidence: z.array(EvidenceRefSchema),
  policy_reference: z.string().nullable().default(null),
  recommended_action: z.string().nullable().default(null),
  verification_status: VerificationStatusSchema.default("pending"),
  summary: z.string().default(""),
});
export type Finding = z.infer<typeof FindingSchema>;
