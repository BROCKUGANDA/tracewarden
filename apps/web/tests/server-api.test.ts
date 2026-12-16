import { afterAll, afterEach, beforeEach, describe, expect, test } from "bun:test";
import { NextRequest } from "next/server";
import { DELETE, GET, POST } from "../src/app/api/auth/session/route";
import { POST as demoPOST } from "../src/app/api/auth/demo/route";
import {
  API_SESSION_COOKIE,
  API_SESSION_TTL_MS,
  openApiCredential,
  sealApiCredential,
} from "../src/lib/server/api-session";
import { GET as proxyGet, POST as proxyPost } from "../src/app/api/backend/[...path]/route";

const SESSION_SECRET = "a".repeat(64);
const API_KEY = "twk_fixture_private_key";
const IDENTITY = {
  tenant_id: "tenant-1",
  organization_slug: "acme",
  organization_name: "Acme Security",
  user_id: "user-1",
  user_email: "analyst@example.com",
  role: "analyst",
  scopes: ["traces:read"],
};

const originalSecret = process.env.TRACEWARDEN_WEB_SESSION_SECRET;
const originalApiUrl = process.env.TRACEWARDEN_API_URL;
const originalFetch = globalThis.fetch;

beforeEach(() => {
  process.env.TRACEWARDEN_WEB_SESSION_SECRET = SESSION_SECRET;
  process.env.TRACEWARDEN_API_URL = "http://api.example";
});

afterEach(() => {
  globalThis.fetch = originalFetch;
});

afterAll(() => {
  if (originalSecret === undefined) delete process.env.TRACEWARDEN_WEB_SESSION_SECRET;
  else process.env.TRACEWARDEN_WEB_SESSION_SECRET = originalSecret;
  if (originalApiUrl === undefined) delete process.env.TRACEWARDEN_API_URL;
  else process.env.TRACEWARDEN_API_URL = originalApiUrl;
});

function request(
  url: string,
  method: string,
  options: { cookie?: string; origin?: string; body?: string } = {},
): NextRequest {
  const headers = new Headers({ Accept: "application/json" });
  if (options.cookie) headers.set("cookie", options.cookie);
  if (options.origin) headers.set("origin", options.origin);
  if (options.body !== undefined) headers.set("content-type", "application/json");
  const init = options.body === undefined
    ? { method, headers }
    : { method, headers, body: options.body };
  return new NextRequest(url, init);
}

describe("encrypted web API session", () => {
  test("seals credentials without putting the API key in the cookie value", () => {
    const sealed = sealApiCredential(API_KEY, 1000);
    expect(sealed).not.toContain(API_KEY);
    expect(openApiCredential(sealed, 1001)).toBe(API_KEY);
    expect(openApiCredential(sealed, 1000 + API_SESSION_TTL_MS)).toBeNull();
  });

  test("rejects a modified cookie", () => {
    const parts = sealApiCredential(API_KEY).split(".");
    parts[2] = (parts[2]?.startsWith("A") ? "B" : "A") + (parts[2]?.slice(1) ?? "");
    expect(openApiCredential(parts.join("."))).toBeNull();
  });

  test("validates credentials server-side and returns only identity", async () => {
    let upstreamUrl = "";
    let upstreamAuthorization: string | null = null;
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      upstreamUrl = String(input);
      upstreamAuthorization = new Headers(init?.headers).get("authorization");
      return Response.json(IDENTITY);
    }) as unknown as typeof fetch;

    const response = await POST(
      request("http://app.example/api/auth/session", "POST", {
        origin: "http://app.example",
        body: JSON.stringify({ apiKey: API_KEY }),
      }),
    );
    const cookie = response.cookies.get(API_SESSION_COOKIE);

    expect(response.status).toBe(200);
    expect(upstreamUrl).toBe("http://api.example/api/v1/me");
    expect(upstreamAuthorization as string | null).toBe("Bearer " + API_KEY);
    expect(cookie?.httpOnly).toBe(true);
    expect(cookie?.sameSite).toBe("strict");
    expect(cookie?.value).not.toContain(API_KEY);
    expect(JSON.stringify(await response.json())).not.toContain(API_KEY);
  });

  test("rejects cross-origin sign-in before contacting the API", async () => {
    let called = false;
    globalThis.fetch = (async () => {
      called = true;
      return Response.json(IDENTITY);
    }) as unknown as typeof fetch;

    const response = await POST(
      request("http://app.example/api/auth/session", "POST", {
        origin: "http://attacker.example",
        body: JSON.stringify({ apiKey: API_KEY }),
      }),
    );
    expect(response.status).toBe(403);
    expect(called).toBe(false);
  });

  test("one-click demo login fails closed without a configured demo key", async () => {
    delete process.env.TRACEWARDEN_DEMO_API_KEY;
    let called = false;
    globalThis.fetch = (async () => {
      called = true;
      return Response.json(IDENTITY);
    }) as unknown as typeof fetch;

    const response = await demoPOST(
      request("http://app.example/api/auth/demo", "POST", { origin: "http://app.example" }),
    );
    expect(response.status).toBe(503);
    expect(called).toBe(false);
  });

  test("one-click demo login seals the configured key and marks the session as demo", async () => {
    process.env.TRACEWARDEN_DEMO_API_KEY = "twk_fixture_demo_key";
    let upstreamAuthorization: string | null = null;
    globalThis.fetch = (async (_input: RequestInfo | URL, init?: RequestInit) => {
      upstreamAuthorization = new Headers(init?.headers).get("authorization");
      return Response.json(IDENTITY);
    }) as unknown as typeof fetch;

    const response = await demoPOST(
      request("http://app.example/api/auth/demo", "POST", { origin: "http://app.example" }),
    );
    const cookie = response.cookies.get(API_SESSION_COOKIE);
    const body = (await response.json()) as { identity: { scopes: string[] } };

    expect(response.status).toBe(200);
    expect(upstreamAuthorization as string | null).toBe("Bearer twk_fixture_demo_key");
    expect(cookie?.httpOnly).toBe(true);
    expect(cookie?.value).not.toContain("twk_fixture_demo_key");
    expect(openApiCredential(cookie?.value)).toBe("twk_fixture_demo_key");
    // The web-side marker that unlocks the clearly-labeled fixture views.
    expect(body.identity.scopes).toContain("demo");
    delete process.env.TRACEWARDEN_DEMO_API_KEY;
  });

  test("revalidates a cookie session and clears it on sign-out", async () => {
    let upstreamAuthorization: string | null = null;
    globalThis.fetch = (async (_input: RequestInfo | URL, init?: RequestInit) => {
      upstreamAuthorization = new Headers(init?.headers).get("authorization");
      return Response.json(IDENTITY);
    }) as unknown as typeof fetch;

    const sealed = sealApiCredential(API_KEY);
    const sessionResponse = await GET(
      request("http://app.example/api/auth/session", "GET", {
        cookie: API_SESSION_COOKIE + "=" + sealed,
      }),
    );
    expect(sessionResponse.status).toBe(200);
    expect(upstreamAuthorization as string | null).toBe("Bearer " + API_KEY);
    expect(JSON.stringify(await sessionResponse.json())).not.toContain(API_KEY);

    const logoutResponse = await DELETE(
      request("http://app.example/api/auth/session", "DELETE", {
        origin: "http://app.example",
        cookie: API_SESSION_COOKIE + "=" + sealed,
      }),
    );
    expect(logoutResponse.status).toBe(200);
    expect(logoutResponse.cookies.get(API_SESSION_COOKIE)?.maxAge).toBe(0);
  });

  test("proxies tenant requests with server-side credentials only", async () => {
    let upstreamUrl = "";
    let upstreamAuthorization: string | null = null;
    let upstreamMethod = "";
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      upstreamUrl = String(input);
      upstreamAuthorization = new Headers(init?.headers).get("authorization");
      upstreamMethod = init?.method ?? "";
      return Response.json({ items: [] }, { headers: { "x-request-id": "req-1" } });
    }) as unknown as typeof fetch;

    const sealed = sealApiCredential(API_KEY);
    const context = { params: Promise.resolve({ path: ["api", "v1", "traces"] }) };
    const response = await proxyPost(
      request("http://app.example/api/backend/api/v1/traces?limit=5", "POST", {
        origin: "http://app.example",
        cookie: API_SESSION_COOKIE + "=" + sealed,
        body: "{}",
      }),
      context,
    );

    expect(response.status).toBe(200);
    expect(upstreamUrl).toBe("http://api.example/api/v1/traces?limit=5");
    expect(upstreamMethod).toBe("POST");
    expect(upstreamAuthorization as string | null).toBe("Bearer " + API_KEY);
    expect(response.headers.get("x-request-id")).toBe("req-1");
  });

  test("refuses API proxy calls without an authenticated cookie", async () => {
    let called = false;
    globalThis.fetch = (async () => {
      called = true;
      return Response.json({});
    }) as unknown as typeof fetch;

    const context = { params: Promise.resolve({ path: ["api", "v1", "traces"] }) };
    const response = await proxyGet(
      request("http://app.example/api/backend/api/v1/traces", "GET"),
      context,
    );
    expect(response.status).toBe(401);
    expect(called).toBe(false);
  });

  test("public access-request POST reaches the API without a session cookie", async () => {
    let upstreamAuthorization: string | null = "unset";
    globalThis.fetch = (async (_input: RequestInfo | URL, init?: RequestInit) => {
      upstreamAuthorization = new Headers(init?.headers).get("authorization");
      return Response.json({ received: true });
    }) as unknown as typeof fetch;

    const context = { params: Promise.resolve({ path: ["api", "v1", "access-requests"] }) };
    const response = await proxyPost(
      request("http://app.example/api/backend/api/v1/access-requests", "POST", {
        origin: "http://app.example",
        body: JSON.stringify({
          organization_name: "Acme",
          contact_email: "ada@example.com",
          intended_use: "agent security reviews",
        }),
      }),
      context,
    );
    expect(response.status).toBe(200);
    expect(upstreamAuthorization).toBeNull();

    // Non-POST or other paths stay authenticated.
    const refused = await proxyGet(request("http://app.example/api/backend/api/v1/access-requests", "GET"), {
      params: Promise.resolve({ path: ["api", "v1", "access-requests"] }),
    });
    expect(refused.status).toBe(401);
  });

  test("returns a service configuration error for an invalid upstream origin", async () => {
    let called = false;
    process.env.TRACEWARDEN_API_URL = "file:///etc/passwd";
    globalThis.fetch = (async () => {
      called = true;
      return Response.json({});
    }) as unknown as typeof fetch;

    const sealed = sealApiCredential(API_KEY);
    const context = { params: Promise.resolve({ path: ["api", "v1", "traces"] }) };
    const response = await proxyGet(
      request("http://app.example/api/backend/api/v1/traces", "GET", {
        cookie: API_SESSION_COOKIE + "=" + sealed,
      }),
      context,
    );

    expect(response.status).toBe(503);
    expect(await response.json()).toEqual({ error: "api_service_not_configured" });
    expect(called).toBe(false);
  });
});
