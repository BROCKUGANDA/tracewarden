import { describe, expect, test } from "bun:test";
import { probeApi } from "../src/lib/api-source";

const BASE = "https://api.example";

function fakeFetch(handler: (url: string, init?: RequestInit) => Response | Promise<Response>) {
  // Drop signal: bun's native fetch validates it, which a fake never needs.
  return (async (input: RequestInfo | URL, init?: RequestInit) => {
    // Drop signal: bun's native fetch validates it, which a fake never needs.
    const { signal: _dropped, ...rest } = init ?? {};
    return handler(String(input), rest);
  }) as unknown as typeof fetch;
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

describe("probeApi", () => {
  test("without a key it stays on labeled demo data", async () => {
    const status = await probeApi(fakeFetch(() => json({})), BASE, "");
    expect(status.source).toBe("mock");
    expect(status.mode).toBe("simulated");
  });

  test("reads identity from /me and sends the key", async () => {
    let seenAuth: string | null = null;
    let seenUrl = "";
    const status = await probeApi(
      fakeFetch((url, init) => {
        seenUrl = url;
        seenAuth = new Headers(init?.headers).get("authorization");
        return json({ role: "owner", organization_slug: "tracewarden", user_email: "a@b" });
      }),
      BASE,
      "twk_test",
    );
    expect(seenUrl).toBe(`${BASE}/api/v1/me`);
    // Assigned inside the fetch callback; widen past the null narrowing.
    expect(seenAuth as string | null).toBe("Bearer twk_test");
    expect(status.source).toBe("live");
    expect(status.identity).toEqual({ role: "owner", organizationSlug: "tracewarden", userEmail: "a@b" });
  });

  test("403 from /me is a denial, not a live session", async () => {
    const status = await probeApi(fakeFetch(() => json({ detail: "forbidden" }, 403)), BASE, "twk_test");
    expect(status.source).toBe("denied");
    expect(status.mode).toBe("simulated");
  });

  test("401 or 5xx stays on demo data", async () => {
    const status = await probeApi(fakeFetch(() => json({}, 401)), BASE, "twk_test");
    expect(status.source).toBe("error");
  });

  test("network failure resolves to error, never throws", async () => {
    const status = await probeApi(
      fakeFetch(() => {
        throw new Error("connection refused");
      }),
      BASE,
      "twk_test",
    );
    expect(status.source).toBe("error");
    expect(status.detail).toContain("connection refused");
  });
});
