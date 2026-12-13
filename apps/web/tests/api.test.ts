import { describe, expect, test } from "bun:test";
import { ECONOMIC_METRICS, METRIC_GROUPS, MINERS, SUBNET_NODES, VALIDATORS, toolInvocations, weightedComposite, createHttpApi, MOCK_API, demoTrace } from "@/lib/api";
import { toTraceSummary, toWebhook } from "@/lib/use-api";
import { DEFAULT_SCORING_WEIGHTS } from "@tracewarden/shared-types";
import { layoutNodes } from "@/components/subnet/subnet-layout";
import type { SubnetNeuron } from "@/components/subnet/subnet-data";

describe("metrics always carry provenance", () => {
  test("every metric has a source with mode and observation window", () => {
    for (const group of Object.values(METRIC_GROUPS)) {
      for (const m of group) {
        expect(m.source.label.length).toBeGreaterThan(0);
        expect(["simulated", "live"]).toContain(m.source.mode);
        expect(Date.parse(m.source.observedFrom)).not.toBeNaN();
        expect(Date.parse(m.source.observedTo)).not.toBeNaN();
        expect(m.source.observedTo >= m.source.observedFrom).toBe(true);
      }
    }
  });

  test("metric ids are unique within a group", () => {
    for (const group of Object.values(METRIC_GROUPS)) {
      const ids = group.map((m) => m.id);
      expect(new Set(ids).size).toBe(ids.length);
    }
  });
});

describe("deterministic mock data", () => {
  test("miner uids are unique and ranks are a permutation of 1..n", () => {
    const uids = MINERS.map((m) => m.uid);
    expect(new Set(uids).size).toBe(uids.length);
    const ranks = MINERS.map((m) => m.rank).sort((a, b) => a - b);
    expect(ranks).toEqual(MINERS.map((_, i) => i + 1));
  });

  test("composite score matches the weighted components within tolerance", () => {
    for (const m of MINERS) {
      const expected = weightedComposite(m.composite, DEFAULT_SCORING_WEIGHTS);
      expect(Math.abs(m.compositeScore - expected)).toBeLessThan(0.0005);
    }
  });

  test("subnet nodes = validators + miners", () => {
    expect(SUBNET_NODES.length).toBe(VALIDATORS.length + MINERS.length);
  });

  test("economic metrics are present", () => {
    expect(ECONOMIC_METRICS.length).toBeGreaterThanOrEqual(4);
  });
});

describe("toolInvocations", () => {
  test("derives counts from the trace and sums to the number of tool events", () => {
    const inv = toolInvocations(demoTrace);
    const toolEvents = demoTrace.events.filter((e) => e.tool !== null).length;
    expect(inv.reduce((a, t) => a + t.calls, 0)).toBe(toolEvents);
    const http = inv.find((t) => t.tool === "http.post");
    expect(http?.calls).toBe(2);
    expect(http?.denied).toBe(1);
    expect(http?.succeeded).toBe(1);
  });
});

describe("subnet layout", () => {
  const neurons: SubnetNeuron[] = [
    { id: "neuron-0", uid: 0, hotkey: "5Fval", coldkey: "5Cval", role: "validator", stake: 10, incentive: 0.5, emission: 1, rank: 0.4, trust: 0.3, consensus: 0.2, validatorPermit: true, active: true },
    { id: "neuron-1", uid: 1, hotkey: "5Fminer", coldkey: "5Cminer", role: "miner", stake: 2, incentive: 0.2, emission: 0.5, rank: 0.6, trust: 0.1, consensus: 0.1, validatorPermit: false, active: true },
  ];
  test("places every neuron exactly once", () => {
    const positions = layoutNodes(neurons);
    expect(positions.size).toBe(neurons.length);
  });
});

describe("api adapters", () => {
  test("mock adapter resolves typed data and rejects unknown traces", async () => {
    expect(MOCK_API.mode).toBe("simulated");
    const overview = await MOCK_API.getNetworkOverview();
    expect(overview.netuid).toBeGreaterThan(0);
    await expect(MOCK_API.getTrace("does-not-exist")).rejects.toThrow();
    const trace = await MOCK_API.getTrace(demoTrace.trace_id);
    expect(trace.trace_id).toBe(demoTrace.trace_id);
  });

  test("http adapter targets the configured base url", () => {
    const http = createHttpApi();
    expect(http.baseUrl).toBe("/api/backend");
    expect(http.mode).toBe("live");
  });
});

describe("tenant API mappers preserve missing data", () => {
  test("trace analysis fields remain unavailable when the API omits them", () => {
    const summary = toTraceSummary({
      id: "record-live-1",
      trace_id: "trace-live-1",
      source_system: "otlp",
      submitted_at: "2026-12-10T00:00:00.000Z",
      event_count: 3,
    });

    expect(summary.suspiciousCount).toBeNull();
    expect(summary.findings).toBeNull();
    expect(summary.severity).toBeNull();
    expect(summary.status).toBe("unknown");
  });

  test("webhook success rate remains unavailable without delivery totals", () => {
    const webhook = toWebhook({
      id: "wh-live",
      url: "https://hooks.example.test/events",
      events: ["finding.created"],
      is_active: true,
      failure_count: 1,
      last_delivery_at: null,
    });

    expect(webhook.successRate).toBeNull();
    expect(webhook.lastDelivery).toBeNull();
  });

  test("webhook success rate uses valid attempted and successful totals only", () => {
    const webhook = toWebhook({
      id: "wh-live",
      url: "https://hooks.example.test/events",
      events: [],
      is_active: true,
      failure_count: 1,
      last_delivery_at: null,
      attempted_count: 4,
      successful_count: 3,
    });
    const noAttempts = toWebhook({
      id: "wh-empty",
      url: "https://hooks.example.test/empty",
      events: [],
      is_active: true,
      failure_count: 0,
      last_delivery_at: null,
      attempted_count: 0,
      successful_count: 0,
    });

    expect(webhook.successRate).toBe(0.75);
    expect(noAttempts.successRate).toBeNull();
  });
});

describe("live trace detail adapter", () => {
  test("fetches detail by database record id from the tenant API", async () => {
    const originalFetch = globalThis.fetch;
    let requestedUrl = "";
    const detail = {
      id: "record-1",
      trace_id: "trace-live-1",
      schema_version: "1.0.0",
      source_system: "otlp",
      submitted_at: "2026-12-10T00:00:00.000Z",
      events: [],
    };
    Object.defineProperty(globalThis, "fetch", {
      configurable: true,
      value: async (input: RequestInfo | URL) => {
        requestedUrl = String(input);
        return new Response(JSON.stringify(detail), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      },
    });

    try {
      const trace = await createHttpApi("/api/backend").getTrace("record-1");
      expect(requestedUrl).toBe("/api/backend/api/v1/traces/record-1");
      expect(trace.trace_id).toBe("trace-live-1");
      expect(trace.events).toEqual([]);
    } finally {
      Object.defineProperty(globalThis, "fetch", {
        configurable: true,
        value: originalFetch,
      });
    }
  });
});
