/** Clear the same-origin server session before discarding the local identity. */
export async function clearApiSession(): Promise<void> {
  try {
    await fetch("/api/auth/session", {
      method: "DELETE",
      headers: { Accept: "application/json" },
      credentials: "same-origin",
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
  } catch {
    // The browser session still expires at the server-set cookie TTL.
  }
}
