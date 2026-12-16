/**
 * Identity lookup shared by the credential login and the one-click demo
 * login: verify an API credential against the TRACEWARDEN API's `/me`.
 */
import { apiOrigin } from "@/lib/server/api-session";

// Free-tier API cold starts can exceed 8s; identity fetch is on the login
// critical path, so allow a full cold-start window before giving up.
const IDENTITY_TIMEOUT_MS = 30000;

export interface ApiIdentityResponse {
  tenant_id: string;
  organization_slug: string;
  organization_name: string;
  user_id: string;
  user_email: string;
  role: string;
  scopes: string[];
}

export function validIdentity(value: unknown): value is ApiIdentityResponse {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Record<string, unknown>;
  return (
    typeof candidate.tenant_id === "string" &&
    typeof candidate.organization_slug === "string" &&
    typeof candidate.organization_name === "string" &&
    typeof candidate.user_id === "string" &&
    typeof candidate.user_email === "string" &&
    typeof candidate.role === "string" &&
    Array.isArray(candidate.scopes) &&
    candidate.scopes.every((scope) => typeof scope === "string")
  );
}

export async function fetchIdentity(apiKey: string): Promise<Response> {
  return fetch(new URL("/api/v1/me", apiOrigin()), {
    method: "GET",
    headers: {
      Accept: "application/json",
      Authorization: "Bearer " + apiKey,
    },
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(IDENTITY_TIMEOUT_MS),
  });
}

export async function identityResponse(
  upstream: Response,
): Promise<ApiIdentityResponse | null> {
  if (!upstream.ok) return null;
  try {
    const value: unknown = await upstream.json();
    return validIdentity(value) ? value : null;
  } catch {
    return null;
  }
}
