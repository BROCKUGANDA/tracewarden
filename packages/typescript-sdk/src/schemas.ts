/**
 * Zod schemas for every response body this SDK consumes. Request bodies are
 * built from the canonical contracts in `@tracewarden/shared-types`, and
 * responses are validated before they reach typed callers so a server-side
 * schema drift surfaces as a `TracewardenValidationError`, not a runtime
 * `undefined` deep in user code.
 */
import { z } from "zod";
import { FindingSchema } from "@tracewarden/shared-types";

export const HealthSchema = z.object({
  status: z.enum(["ok", "degraded"]),
  version: z.string().optional(),
});
export type Health = z.infer<typeof HealthSchema>;

/** Result of POST /v1/traces: the trace was stored and analyzed. */
export const TraceSubmissionSchema = z.object({
  trace_id: z.string().min(1),
  accepted: z.boolean(),
  event_count: z.number().int().nonnegative(),
  findings: z.array(FindingSchema),
});
export type TraceSubmission = z.infer<typeof TraceSubmissionSchema>;

/** Cursor-paginated finding list. */
export const FindingPageSchema = z.object({
  items: z.array(FindingSchema),
  next_cursor: z.string().nullable(),
});
export type FindingPage = z.infer<typeof FindingPageSchema>;

/** Error envelope the API returns for 4xx/5xx when it can. */
export const ApiErrorBodySchema = z.object({
  code: z.string().optional(),
  message: z.string().optional(),
  request_id: z.string().optional(),
});
export type ApiErrorBody = z.infer<typeof ApiErrorBodySchema>;
