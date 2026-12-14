/**
 * Authentication is pluggable: callers can pass a static bearer token, or a
 * function that mints one on demand (e.g. a rotating API key or a signed
 * session). The SDK never persists credentials.
 */
export interface AuthProvider {
  /** Return the value for the `Authorization` header, or undefined to omit it. */
  authorization(): string | undefined | Promise<string | undefined>;
  /**
   * Optional full header set for schemes that do not use `Authorization`
   * (e.g. `X-API-Key`). Merged into every request; `authorization()` may
   * return undefined when this is provided.
   */
  authHeaders?():
    | Record<string, string>
    | undefined
    | Promise<Record<string, string> | undefined>;
}

/** Static `Bearer <token>` auth. */
export function bearerAuth(token: string): AuthProvider {
  return { authorization: () => `Bearer ${token}` };
}

/** `X-API-Key: <key>` auth for deployments that prefer a dedicated header. */
export function apiKeyAuth(key: string): AuthProvider {
  return {
    authorization: () => undefined,
    authHeaders: () => ({ "X-API-Key": key }),
  };
}

/** Wrap an async token source, e.g. one backed by a secret manager. */
export function dynamicAuth(fn: () => string | undefined | Promise<string | undefined>): AuthProvider {
  return { authorization: fn };
}

/**
 * Derive an AuthProvider from an explicit option or environment variables
 * (`TRACEWARDEN_API_KEY`). Returns undefined when nothing is configured so
 * unauthenticated local instances still work.
 */
export function resolveAuth(
  auth: AuthProvider | string | undefined,
  env: Record<string, string | undefined> = (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env ?? {},
): AuthProvider | undefined {
  if (typeof auth === "string") return bearerAuth(auth);
  if (auth !== undefined) return auth;
  const key = env.TRACEWARDEN_API_KEY;
  return key === undefined || key === "" ? undefined : bearerAuth(key);
}
