/**
 * Typed JSON requests through the same-origin Next.js API proxy.
 *
 * The proxy attaches the encrypted HttpOnly API credential server-side, so
 * browser code never sees the key. Errors carry the API's problem detail.
 */
export class LiveApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly body?: unknown,
  ) {
    super(message);
    this.name = "LiveApiError";
  }
}

export async function liveRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set("Accept", "application/json");
  if (init?.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch("/api/backend" + path, {
    ...init,
    headers,
    credentials: "same-origin",
    cache: "no-store",
  });
  if (!res.ok) {
    let body: unknown;
    let detail = `${res.status} ${res.statusText}`;
    try {
      body = await res.json();
      const problem = body as { detail?: unknown; title?: unknown };
      if (typeof problem.detail === "string") detail = problem.detail;
      else if (typeof problem.title === "string") detail = problem.title;
    } catch {
      // Non-JSON error body; keep the HTTP status text.
    }
    throw new LiveApiError(res.status, detail, body);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
