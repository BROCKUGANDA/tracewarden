import { describe, expect, test } from "bun:test";
import { probeApi } from "../src/lib/api-source";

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

describe("probeApi", () => {
  test("without an HttpOnly session it stays on labeled demo data", async () => {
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
    });
  });

  test("403 from the session route is a denial, not live data", async () => {
    const status = await probeApi(fakeFetch(() => json({ error: "workspace_access_denied" }, 403)));
    expect(status.source).toBe("denied");
    expect(status.mode).toBe("simulated");
  });

  test("server errors stay on demo data", async () => {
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
});
