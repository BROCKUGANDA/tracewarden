import { describe, expect, test } from "bun:test";
import { TraceSchema, validateTrace, orderedEvents } from "../src/index.js";

const base = {
  trace_id: "t1",
  schema_version: "1.0.0",
  source_system: "test",
  submitted_at: "2026-01-01T00:00:00Z",
};

const ev = (id: string, parent: string | null, ts: string) => ({
  event_id: id,
  trace_id: "t1",
  parent_event_id: parent,
  timestamp: ts,
  actor: "agent",
  action: "tool_call",
  source_system: "test",
});

describe("trace validation", () => {
  test("accepts a well-formed trace", () => {
    const trace = TraceSchema.parse({ ...base, events: [ev("a", null, "2026-01-01T00:00:01Z"), ev("b", "a", "2026-01-01T00:00:02Z")] });
    expect(validateTrace(trace)).toEqual({ ok: true, issues: [] });
  });

  test("flags duplicate event ids", () => {
    const trace = TraceSchema.parse({ ...base, events: [ev("a", null, "2026-01-01T00:00:01Z"), ev("a", null, "2026-01-01T00:00:02Z")] });
    const r = validateTrace(trace);
    expect(r.ok).toBe(false);
    expect(r.issues.map((i) => i.code)).toContain("duplicate_event_id");
  });

  test("flags missing parent", () => {
    const trace = TraceSchema.parse({ ...base, events: [ev("b", "ghost", "2026-01-01T00:00:01Z")] });
    expect(validateTrace(trace).issues.map((i) => i.code)).toContain("invalid_parent");
  });

  test("detects parent cycles", () => {
    const trace = TraceSchema.parse({
      ...base,
      events: [ev("a", "b", "2026-01-01T00:00:01Z"), ev("b", "a", "2026-01-01T00:00:02Z")],
    });
    expect(validateTrace(trace).issues.map((i) => i.code)).toContain("cycle");
  });

  test("rejects unsupported major schema version", () => {
    const trace = TraceSchema.parse({ ...base, schema_version: "2.0.0", events: [ev("a", null, "2026-01-01T00:00:01Z")] });
    expect(validateTrace(trace).issues.map((i) => i.code)).toContain("unsupported_schema_version");
  });

  test("orders events chronologically", () => {
    const trace = TraceSchema.parse({
      ...base,
      events: [ev("b", null, "2026-01-01T00:00:05Z"), ev("a", null, "2026-01-01T00:00:01Z")],
    });
    expect(orderedEvents(trace).map((e) => e.event_id)).toEqual(["a", "b"]);
  });
});
