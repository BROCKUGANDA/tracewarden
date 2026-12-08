import { describe, expect, test } from "bun:test";
import { buildTimeline, eventOffsetLabel } from "@/components/trace/trace-utils";
import { demoBenignTrace, demoSuspiciousEventIds, demoTrace } from "@/lib/fixtures";
import { validateTrace } from "@tracewarden/shared-types";

describe("buildTimeline", () => {
  test("orders events chronologically and computes parent depth", () => {
    const rows = buildTimeline(demoTrace, demoSuspiciousEventIds);
    expect(rows.length).toBe(demoTrace.events.length);
    // ev_01 is root (depth 0), ev_03 is a child of ev_02 which is a child of ev_01 → depth 2
    const byId = new Map(rows.map((r) => [r.event.event_id, r]));
    expect(byId.get("ev_01")?.depth).toBe(0);
    expect(byId.get("ev_03")?.depth).toBe(2);
    // offsets are monotonic
    const offsets = rows.map((r) => r.offsetMs);
    for (let i = 1; i < offsets.length; i++) expect(offsets[i]!).toBeGreaterThanOrEqual(offsets[i - 1]!);
  });

  test("flags denied events as suspicious even if not in the id list", () => {
    const rows = buildTimeline(demoTrace, []);
    const denied = rows.find((r) => r.event.execution_result === "denied");
    expect(denied?.suspicious).toBe(true);
  });

  test("flags listed suspicious ids", () => {
    const rows = buildTimeline(demoTrace, demoSuspiciousEventIds);
    for (const id of demoSuspiciousEventIds) {
      expect(rows.find((r) => r.event.event_id === id)?.suspicious).toBe(true);
    }
  });
});

describe("trace fixtures", () => {
  test("demo trace is structurally valid", () => {
    expect(validateTrace(demoTrace).ok).toBe(true);
  });
  test("benign control trace is structurally valid and has no denials", () => {
    expect(validateTrace(demoBenignTrace).ok).toBe(true);
    expect(demoBenignTrace.events.every((e) => e.execution_result !== "denied")).toBe(true);
  });
});

describe("eventOffsetLabel", () => {
  test("uses ms under one second and seconds above", () => {
    expect(eventOffsetLabel(400)).toBe("+400ms");
    expect(eventOffsetLabel(1200)).toBe("+1.2s");
    expect(eventOffsetLabel(11_500)).toBe("+11.5s");
  });
});
