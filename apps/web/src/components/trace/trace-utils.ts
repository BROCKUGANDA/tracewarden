import { orderedEvents, type Trace, type TraceEvent } from "@tracewarden/shared-types";

export interface TimelineRow {
  event: TraceEvent;
  depth: number;
  offsetMs: number;
  durationMs: number;
  suspicious: boolean;
}

/**
 * Build a timeline from a trace: events in chronological order, indented by
 * parent depth, with time offsets from the first event. An event is flagged
 * suspicious when its id is in `suspiciousIds` OR its result is a denial.
 */
export function buildTimeline(trace: Trace, suspiciousIds: readonly string[]): TimelineRow[] {
  const ordered = orderedEvents(trace);
  const start = ordered[0] ? Date.parse(ordered[0].timestamp) : 0;
  const depth = new Map<string, number>();
  const byId = new Map(trace.events.map((e) => [e.event_id, e]));

  const depthOf = (e: TraceEvent): number => {
    const cached = depth.get(e.event_id);
    if (cached !== undefined) return cached;
    let d = 0;
    let cursor: TraceEvent | undefined = e;
    const seen = new Set<string>();
    while (cursor?.parent_event_id && !seen.has(cursor.event_id)) {
      seen.add(cursor.event_id);
      cursor = byId.get(cursor.parent_event_id);
      d += 1;
      if (d > 32) break;
    }
    depth.set(e.event_id, d);
    return d;
  };

  const suspicious = new Set(suspiciousIds);
  return ordered.map((event, i) => {
    const t = Date.parse(event.timestamp);
    const next = ordered[i + 1];
    const nextT = next ? Date.parse(next.timestamp) : t + 120;
    return {
      event,
      depth: depthOf(event),
      offsetMs: t - start,
      durationMs: Math.max(0, nextT - t),
      suspicious: suspicious.has(event.event_id) || event.execution_result === "denied",
    };
  });
}

export const RESULT_STYLE: Record<TraceEvent["execution_result"], string> = {
  success: "text-[color:var(--semantic-verified)]",
  failure: "text-[color:var(--semantic-critical)]",
  denied: "text-[color:var(--semantic-high)]",
  partial: "text-[color:var(--semantic-medium)]",
  unknown: "text-[color:var(--semantic-neutral)]",
};

export function eventOffsetLabel(ms: number): string {
  if (ms < 1000) return `+${ms}ms`;
  const s = (ms / 1000).toFixed(ms < 10_000 ? 2 : 1);
  const trimmed = s.includes(".") ? s.replace(/0+$/, "").replace(/\.$/, "") : s;
  return `+${trimmed}s`;
}
