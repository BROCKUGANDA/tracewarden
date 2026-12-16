import { describe, expect, test } from "bun:test";
import { MOCK_API } from "../src/lib/api";
import { demoDataAllowed, probeApi, sourceFor, withStale } from "../src/lib/api-source";

function fakeFetch(handler: (url: string, init?: RequestInit) => Response | Promise<Response>) {
  return (async (input: RequestInfo | URL, init?: RequestInit) => {
    const { signal: _dropped, ...rest } = init ?? {};
    return handler(String(input), rest);
  }) as unknown as typeof fetch;
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

const identity = {
  tenant_id: "t-1",
  organization_slug: "acme",
  organization_name: "Acme",
  user_id: "u-1",
  user_email: "ada@example.com",
  role: "analyst",
  scopes: ["traces:read"],
};

describe("withStale", () => {
  const live = {
    label: "tracewarden-api /test",
    mode: "live" as const,
    observedFrom: "2026-12-01T00:00:00.000Z",
    observedTo: "2026-12-08T00:00:00.000Z",
  };

  test("fresh live data stays live", () => {
    expect(withStale(live, 1_000_000, 1_000_000 + 60_000).mode).toBe("live");
  });

  test("data older than the threshold is stale", () => {
    expect(withStale(live, 1_000_000, 1_000_000 + 121_000).mode).toBe("stale");
  });

  test("missing update time is stale for live sources only", () => {
    expect(withStale(live, undefined, 1_000_000).mode).toBe("stale");
    expect(withStale({ ...live, mode: "simulated" as const }, undefined, 1_000_000).mode).toBe(
      "simulated",
    );
  });
});

describe("probeApi", () => {
  test("without an HttpOnly session there is no live source", async () => {
    let seenUrl = "";
    const status = await probeApi(fakeFetch((url) => {
      seenUrl = url;
      return json({ error: "api_session_required" }, 401);
    }));
    expect(seenUrl).toBe("/api/auth/session");
    expect(status.source).toBe("mock");
    expect(status.mode).toBe("simulated");
  });

  test("reads identity from the same-origin session route without sending a key", async () => {
    let seenUrl = "";
    let seenAuthorization: string | null = "unexpected";
    let seenCredentials: RequestCredentials | undefined;
    const status = await probeApi(fakeFetch((url, init) => {
      seenUrl = url;
      seenAuthorization = new Headers(init?.headers).get("authorization");
      seenCredentials = init?.credentials;
      return json({ identity });
    }));
    expect(seenUrl).toBe("/api/auth/session");
    expect(seenAuthorization).toBeNull();
    expect(seenCredentials).toBe("same-origin");
    expect(status.source).toBe("live");
    expect(status.identity).toEqual({
      role: "analyst",
      organizationSlug: "acme",
      userEmail: "ada@example.com",
      scopes: ["traces:read"],
    });
  });

  test("403 from the session route is a denial, not live data", async () => {
    const status = await probeApi(fakeFetch(() => json({ error: "workspace_access_denied" }, 403)));
    expect(status.source).toBe("denied");
    expect(status.mode).toBe("simulated");
  });

  test("server errors are reported, not treated as live", async () => {
    const status = await probeApi(fakeFetch(() => json({}, 503)));
    expect(status.source).toBe("error");
    expect(status.mode).toBe("simulated");
  });

  test("network failure resolves to error, never throws", async () => {
    const status = await probeApi(fakeFetch(() => {
      throw new Error("connection refused");
    }));
    expect(status.source).toBe("error");
    expect(status.detail).toContain("proxy");
  });

  test("a normal session is never given the demo adapter", async () => {
    const status = await probeApi(fakeFetch(() => json({ identity })));
    expect(status.source).toBe("live");
    expect(demoDataAllowed(status)).toBe(false);
    expect(sourceFor(status)).not.toBe(MOCK_API);
  });

  test("only the explicit demo scope unlocks demo data", async () => {
    const status = await probeApi(
      fakeFetch(() => json({ identity: { ...identity, scopes: ["traces:read", "demo"] } })),
    );
    expect(demoDataAllowed(status)).toBe(true);
    // A demo workspace still talks to the live API where an endpoint exists;
    // the scope only permits fixtures for views without one.
    expect(sourceFor(status)?.mode).toBe("live");
  });

  test("an error status has no data source at all", () => {
    const status = {
      source: "error" as const,
      mode: "simulated" as const,
      baseUrl: "/api/backend",
      detail: "down",
      checkedAt: new Date().toISOString(),
    };
    expect(demoDataAllowed(status)).toBe(false);
    expect(sourceFor(status)).toBeNull();
  });
});
