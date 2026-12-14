import { afterEach, describe, expect, test } from "bun:test";
import {
  TracewardenAuthError,
  TracewardenClient,
  TracewardenNotFoundError,
  TracewardenTimeoutError,
  TracewardenUnavailableError,
  TracewardenValidationError,
  apiKeyAuth,
  backoffDelay,
  bearerAuth,
  parseRetryAfter,
} from "../src/index.js";
import type { FetchLike } from "../src/index.js";

const realFetch = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = realFetch;
});

/** Build a fetch stub that returns the given responses in order. */
function stubFetch(responses: Array<Response | (() => Promise<Response>)>): {
  fetch: FetchLike;
  calls: Array<{ url: string; init: RequestInit }>;
} {
  const calls: Array<{ url: string; init: RequestInit }> = [];
  let i = 0;
  const fetch: FetchLike = async (url, init) => {
    calls.push({ url, init });
    const next = responses[Math.min(i++, responses.length - 1)];
    if (next === undefined) throw new Error("no stubbed response");
    return typeof next === "function" ? next() : next.clone();
  };
  return { fetch, calls };
}

const json = (body: unknown, status = 200, headers: Record<string, string> = {}): Response =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });

const trace = {
  trace_id: "t1",
  schema_version: "1.0.0",
  source_system: "test",
  submitted_at: "2026-01-01T00:00:00Z",
  events: [
    {
      event_id: "e1",
      trace_id: "t1",
      parent_event_id: null,
      timestamp: "2026-01-01T00:00:01Z",
      actor: "agent",
      action: "tool_call",
      tool: null,
      resource: null,
      permission_context: null,
      input_ref: null,
      output_ref: null,
      execution_result: "unknown" as const,
      source_system: "test",
      integrity_hash: null,
      data_classification: "internal" as const,
    },
  ],
};

const fastRetry = { maxAttempts: 3, baseDelayMs: 1, maxDelayMs: 5, jitter: 0 };

describe("client requests", () => {
  test("sends auth header and parses a health response", async () => {
    const { fetch, calls } = stubFetch([json({ status: "ok", version: "0.1.0" })]);
    const client = new TracewardenClient({ baseUrl: "https://api.test/", auth: bearerAuth("secret"), fetch });
    const health = await client.health();
    expect(health).toEqual({ status: "ok", version: "0.1.0" });
    expect(calls[0]?.url).toBe("https://api.test/healthz");
    expect((calls[0]?.init.headers as Record<string, string>).authorization).toBe("Bearer secret");
  });

  test("apiKeyAuth sends X-API-Key and no Authorization header", async () => {
    const { fetch, calls } = stubFetch([json({ status: "ok", version: "0.1.0" })]);
    const client = new TracewardenClient({
      baseUrl: "https://api.test/",
      auth: apiKeyAuth("twk_secret"),
      fetch,
    });
    await client.health();
    const headers = calls[0]?.init.headers as Record<string, string>;
    expect(headers["X-API-Key"]).toBe("twk_secret");
    expect(headers.authorization).toBeUndefined();
  });

  test("submits a trace as JSON and validates the response", async () => {
    const { fetch, calls } = stubFetch([
      json({ trace_id: "t1", accepted: true, event_count: 1, findings: [] }),
    ]);
    const client = new TracewardenClient({ baseUrl: "https://api.test", fetch });
    const result = await client.submitTrace(trace);
    expect(result.accepted).toBe(true);
    expect(result.event_count).toBe(1);
    expect(calls[0]?.init.method).toBe("POST");
    expect(JSON.parse(String(calls[0]?.init.body))).toEqual(trace);
  });

  test("paginates findings via cursor until exhausted", async () => {
    const finding = (id: string) => ({
      finding_id: id,
      category: "prompt_injection",
      severity: "high",
      confidence: 0.9,
      evidence: [],
      policy_reference: null,
      recommended_action: null,
      verification_status: "pending",
      summary: "",
    });
    const { fetch } = stubFetch([
      json({ items: [finding("f1")], next_cursor: "c2" }),
      json({ items: [finding("f2")], next_cursor: null }),
    ]);
    const client = new TracewardenClient({ baseUrl: "https://api.test", fetch });
    const all = await client.allFindings();
    expect(all.map((f) => f.finding_id)).toEqual(["f1", "f2"]);
  });
});

describe("error mapping", () => {
  test("401 becomes an auth error", async () => {
    const { fetch } = stubFetch([json({ code: "unauthorized", message: "bad key" }, 401)]);
    const client = new TracewardenClient({ baseUrl: "https://api.test", fetch, retry: { maxAttempts: 1 } });
    const err = await client.health().catch((e: unknown) => e);
    expect(err).toBeInstanceOf(TracewardenAuthError);
    expect((err as TracewardenAuthError).status).toBe(401);
    expect((err as TracewardenAuthError).code).toBe("unauthorized");
  });

  test("404 becomes a not-found error", async () => {
    const { fetch } = stubFetch([json({ message: "missing" }, 404)]);
    const client = new TracewardenClient({ baseUrl: "https://api.test", fetch, retry: { maxAttempts: 1 } });
    const err = await client.listFindings({}).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(TracewardenNotFoundError);
  });

  test("schema drift becomes a validation error", async () => {
    const { fetch } = stubFetch([json({ status: "not-a-status" })]);
    const client = new TracewardenClient({ baseUrl: "https://api.test", fetch });
    const err = await client.health().catch((e: unknown) => e);
    expect(err).toBeInstanceOf(TracewardenValidationError);
    expect((err as TracewardenValidationError).issues.length).toBeGreaterThan(0);
  });
});

describe("retry", () => {
  test("retries 503 then succeeds", async () => {
    const { fetch, calls } = stubFetch([
      json({ message: "unavailable" }, 503),
      json({ status: "ok" }),
    ]);
    const client = new TracewardenClient({ baseUrl: "https://api.test", fetch, retry: fastRetry });
    const health = await client.health();
    expect(health.status).toBe("ok");
    expect(calls.length).toBe(2);
  });

  test("gives up after maxAttempts and surfaces unavailable", async () => {
    const { fetch, calls } = stubFetch([json({ message: "down" }, 502)]);
    const client = new TracewardenClient({ baseUrl: "https://api.test", fetch, retry: fastRetry });
    const err = await client.health().catch((e: unknown) => e);
    expect(err).toBeInstanceOf(TracewardenUnavailableError);
    expect(calls.length).toBe(3);
  });

  test("does not retry a 400", async () => {
    const { fetch, calls } = stubFetch([json({ message: "bad request" }, 400)]);
    const client = new TracewardenClient({ baseUrl: "https://api.test", fetch, retry: fastRetry });
    await client.submitTrace(trace).catch(() => undefined);
    expect(calls.length).toBe(1);
  });

  test("honors Retry-After seconds", async () => {
    const { fetch } = stubFetch([
      json({ message: "slow down" }, 429, { "retry-after": "0" }),
      json({ status: "ok" }),
    ]);
    const client = new TracewardenClient({ baseUrl: "https://api.test", fetch, retry: fastRetry });
    await client.health();
  });

  test("times out slow requests", async () => {
    const hang: FetchLike = (_url, init) =>
      new Promise((_resolve, reject) => {
        init.signal?.addEventListener("abort", () => reject(new Error("aborted")));
      });
    const client = new TracewardenClient({ baseUrl: "https://api.test", fetch: hang, timeoutMs: 10, retry: { maxAttempts: 1 } });
    const err = await client.health().catch((e: unknown) => e);
    expect(err).toBeInstanceOf(TracewardenTimeoutError);
  });
});

describe("retry helpers", () => {
  test("backoff grows then caps", () => {
    const opts = { maxAttempts: 5, baseDelayMs: 100, maxDelayMs: 1000, factor: 2, jitter: 0, retryableStatuses: new Set<number>() };
    expect(backoffDelay(1, opts, () => 0)).toBe(100);
    expect(backoffDelay(2, opts, () => 0)).toBe(200);
    expect(backoffDelay(10, opts, () => 0)).toBe(1000);
  });

  test("parses Retry-After as seconds and as a date", () => {
    expect(parseRetryAfter("2")).toBe(2000);
    expect(parseRetryAfter(null)).toBeUndefined();
    const future = new Date(1_000_000).toUTCString();
    expect(parseRetryAfter(future, 999_000)).toBe(1000);
  });
});
