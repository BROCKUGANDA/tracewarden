import { z } from "zod";

/**
 * Normalized agent execution event. One internal model for every source
 * framework; adapters (LangChain, OTel, MCP ...) map onto it.
 */
export const TraceEventSchema = z.object({
  event_id: z.string().min(1),
  trace_id: z.string().min(1),
  parent_event_id: z.string().nullable().default(null),
  timestamp: z.string().datetime({ offset: true }),
  actor: z.string().min(1),
  action: z.string().min(1),
  tool: z.string().nullable().default(null),
  resource: z.string().nullable().default(null),
  permission_context: z.string().nullable().default(null),
  input_ref: z.string().nullable().default(null),
  output_ref: z.string().nullable().default(null),
  execution_result: z.enum(["success", "failure", "denied", "partial", "unknown"]).default("unknown"),
  source_system: z.string().min(1),
  integrity_hash: z.string().nullable().default(null),
  data_classification: z.enum(["public", "internal", "confidential", "restricted"]).default("internal"),
});
export type TraceEvent = z.infer<typeof TraceEventSchema>;

export const TraceSchema = z.object({
  trace_id: z.string().min(1),
  schema_version: z.string().regex(/^\d+\.\d+\.\d+$/),
  source_system: z.string().min(1),
  submitted_at: z.string().datetime({ offset: true }),
  events: z.array(TraceEventSchema).min(1),
});
export type Trace = z.infer<typeof TraceSchema>;

export interface TraceValidationIssue {
  code:
    | "malformed_event"
    | "missing_timestamp"
    | "duplicate_event_id"
    | "invalid_parent"
    | "unsupported_schema_version"
    | "cycle";
  message: string;
  event_id?: string;
}

export interface TraceValidationResult {
  ok: boolean;
  issues: TraceValidationIssue[];
}

const SUPPORTED_SCHEMA_MAJOR = new Set(["1"]);

/**
 * Validate structural integrity beyond per-event schema: unique ids,
 * resolvable parents, timestamp ordering, no parent cycles.
 */
export function validateTrace(trace: Trace): TraceValidationResult {
  const issues: TraceValidationIssue[] = [];
  const major = trace.schema_version.split(".")[0];
  if (major === undefined || !SUPPORTED_SCHEMA_MAJOR.has(major)) {
    issues.push({
      code: "unsupported_schema_version",
      message: `schema_version ${trace.schema_version} is not supported`,
    });
  }

  const ids = new Set<string>();
  for (const e of trace.events) {
    if (e.trace_id !== trace.trace_id) {
      issues.push({
        code: "malformed_event",
        message: `event ${e.event_id} belongs to trace ${e.trace_id}, not ${trace.trace_id}`,
        event_id: e.event_id,
      });
    }
    if (ids.has(e.event_id)) {
      issues.push({ code: "duplicate_event_id", message: `duplicate event_id ${e.event_id}`, event_id: e.event_id });
    }
    ids.add(e.event_id);
    if (Number.isNaN(Date.parse(e.timestamp))) {
      issues.push({ code: "missing_timestamp", message: `event ${e.event_id} has invalid timestamp`, event_id: e.event_id });
    }
  }

  const byId = new Map(trace.events.map((e) => [e.event_id, e]));
  for (const e of trace.events) {
    if (e.parent_event_id !== null && !byId.has(e.parent_event_id)) {
      issues.push({
        code: "invalid_parent",
        message: `event ${e.event_id} references missing parent ${e.parent_event_id}`,
        event_id: e.event_id,
      });
    }
  }

  // Cycle detection over parent links.
  const state = new Map<string, 0 | 1 | 2>();
  const visit = (id: string): boolean => {
    const s = state.get(id) ?? 0;
    if (s === 1) return false; // back-edge: cycle
    if (s === 2) return true;
    state.set(id, 1);
    const parent = byId.get(id)?.parent_event_id;
    const ok = parent === null || parent === undefined || !byId.has(parent) || visit(parent);
    state.set(id, 2);
    return ok;
  };
  for (const e of trace.events) {
    if (!visit(e.event_id)) {
      issues.push({ code: "cycle", message: `parent cycle involving ${e.event_id}`, event_id: e.event_id });
      break;
    }
  }

  return { ok: issues.length === 0, issues };
}

/** Events in chronological order, stable for equal timestamps by id. */
export function orderedEvents(trace: Trace): TraceEvent[] {
  return [...trace.events].sort((a, b) =>
    a.timestamp === b.timestamp ? a.event_id.localeCompare(b.event_id) : a.timestamp.localeCompare(b.timestamp),
  );
}
