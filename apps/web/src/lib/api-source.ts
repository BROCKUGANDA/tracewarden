/**
 * Runtime data source: the FastAPI service when it is reachable, otherwise
 * the clearly-labeled in-process demo data.
 *
 * The API needs an API key for every tenant-scoped route. The credential used
 * is, in order: the signed-in session's verified credential (from /login), or
 * `NEXT_PUBLIC_TRACEWARDEN_API_KEY` as the shared fallback. When neither
 * works, `source()` returns the MOCK_API adapter and every page labels its
 * numbers as simulated.
 */
import {
  MOCK_API,
  OBSERVATION_WINDOW,
  createHttpApi,
  type DataMode,
  type MetricSource,
  type TracewardenApi,
} from "./api";
import { readSessionApiKey } from "@/stores/session";

export type ApiSource = "live" | "denied" | "mock" | "checking" | "error";

/** The active credential: the signed-in session's key, else the shared key. */
function activeApiKey(): string {
  return readSessionApiKey() ?? API_KEY;
}

/** What /api/v1/me reports about the configured key. */
export interface ApiIdentity {
  role: string;
  organizationSlug: string;
  userEmail: string;
}

export interface ApiStatus {
  source: ApiSource;
  mode: DataMode;
  baseUrl: string;
  /** Human-readable reason when not live. */
  detail: string;
  checkedAt: string;
  identity?: ApiIdentity;
}

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_TRACEWARDEN_API_URL ?? "http://localhost:8000";
export const API_KEY = process.env.NEXT_PUBLIC_TRACEWARDEN_API_KEY ?? "";

/** The HTTP adapter when a key is configured, else the mock adapter. */
export function configuredApi(): TracewardenApi {
  const key = activeApiKey();
  return key ? createHttpApi(API_BASE_URL, key) : MOCK_API;
}

/**
 * Probe the API once. Resolves to a status; never throws.
 * `fetchImpl` is injectable so it can be tested without a server.
 */
export async function probeApi(
  fetchImpl: typeof fetch = fetch,
  baseUrl = API_BASE_URL,
  key = activeApiKey(),
): Promise<ApiStatus> {
  const checkedAt = new Date().toISOString();
  if (!key) {
    return {
      source: "mock",
      mode: "simulated",
      baseUrl,
      detail: `No credential signed in (and NEXT_PUBLIC_TRACEWARDEN_API_KEY unset); showing clearly-labeled demo data. The API at ${baseUrl} requires authentication.`,
      checkedAt,
    };
  }
  try {
    // /me proves the key works and tells us the role. 403 means the key is
    // valid but the tenant's role is too low: privileged data stays locked.
    const res = await fetchImpl(`${baseUrl}/api/v1/me`, {
      headers: { Accept: "application/json", Authorization: `Bearer ${key}` },
      signal: AbortSignal.timeout(3000),
    });
    if (res.status === 403) {
      return {
        source: "denied",
        mode: "simulated",
        baseUrl,
        detail: "API key authenticated but its role cannot access this tenant's data.",
        checkedAt,
      };
    }
    if (!res.ok) {
      return { source: "error", mode: "simulated", baseUrl, detail: `API identity check returned ${res.status}; showing demo data.`, checkedAt };
    }
    const me = (await res.json()) as { role: string; organization_slug: string; user_email: string };
    return {
      source: "live",
      mode: "live",
      baseUrl,
      detail: `Connected to the TRACEWARDEN API as ${me.role} of ${me.organization_slug}.`,
      checkedAt,
      identity: { role: me.role, organizationSlug: me.organization_slug, userEmail: me.user_email },
    };
  } catch (error) {
    const reason = error instanceof Error ? error.message : String(error);
    return {
      source: "error",
      mode: "simulated",
      baseUrl,
      detail: `API unreachable at ${baseUrl} (${reason}); showing clearly-labeled demo data.`,
      checkedAt,
    };
  }
}

/** Adapter for a status: live only when the probe succeeded. */
export function sourceFor(status: ApiStatus | undefined): TracewardenApi {
  if (status?.source === "live") return createHttpApi(status.baseUrl, activeApiKey());
  return MOCK_API;
}

/** Provenance for a labeled number, derived from the current status. */
export function metricSource(status: ApiStatus | undefined, label: string): MetricSource {
  if (status?.source === "live") {
    return {
      label: `tracewarden-api ${label}`,
      mode: "live",
      observedFrom: OBSERVATION_WINDOW.from,
      observedTo: status.checkedAt,
    };
  }
  return {
    label: `${label} (simulated${status?.source === "error" ? ", API offline" : ""})`,
    mode: "simulated",
    observedFrom: OBSERVATION_WINDOW.from,
    observedTo: OBSERVATION_WINDOW.to,
  };
}
