/**
 * Browser data source. Authenticated API traffic stays same-origin and is
 * forwarded by the Next.js server with the encrypted HttpOnly API session.
 *
 * Demo data is only ever served to an explicit demo workspace (the API marks
 * those credentials with the `demo` scope). A normal authenticated session
 * never receives simulated data: a failed request surfaces as an error.
 */
import {
  MOCK_API,
  OBSERVATION_WINDOW,
  createHttpApi,
  type DataMode,
  type MetricSource,
  type TracewardenApi,
} from "./api";

export type ApiSource = "live" | "denied" | "mock" | "checking" | "error";

export interface ApiIdentity {
  role: string;
  organizationSlug: string;
  userEmail: string;
  scopes: string[];
}

export interface ApiStatus {
  source: ApiSource;
  mode: DataMode;
  /** Same-origin API proxy path. The upstream URL is server-only. */
  baseUrl: string;
  detail: string;
  checkedAt: string;
  identity?: ApiIdentity;
}

export const API_BASE_URL = "/api/backend";

export function configuredApi(): TracewardenApi {
  return createHttpApi(API_BASE_URL);
}

/** True only for an explicit demo workspace; never inferred from an error. */
export function demoDataAllowed(status: ApiStatus | undefined): boolean {
  return status?.source === "live" && (status.identity?.scopes.includes("demo") ?? false);
}

/** Check the encrypted server session without reading or sending a browser key. */
export async function probeApi(fetchImpl: typeof fetch = fetch): Promise<ApiStatus> {
  const checkedAt = new Date().toISOString();
  try {
    const res = await fetchImpl("/api/auth/session", {
      headers: { Accept: "application/json" },
      credentials: "same-origin",
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    if (res.status === 401) {
      return {
        source: "mock",
        mode: "simulated",
        baseUrl: API_BASE_URL,
        detail: "No verified API session; showing clearly-labeled demo data.",
        checkedAt,
      };
    }
    if (res.status === 403) {
      return {
        source: "denied",
        mode: "simulated",
        baseUrl: API_BASE_URL,
        detail: "The API credential is valid but cannot access this workspace.",
        checkedAt,
      };
    }
    if (!res.ok) {
      return {
        source: "error",
        mode: "simulated",
        baseUrl: API_BASE_URL,
        detail: "The TRACEWARDEN API session check returned " + res.status + ".",
        checkedAt,
      };
    }

    const payload = (await res.json()) as {
      identity?: {
        role: string;
        organization_slug: string;
        user_email: string;
        scopes?: unknown;
      };
    };
    if (
      !payload.identity ||
      typeof payload.identity.role !== "string" ||
      typeof payload.identity.organization_slug !== "string" ||
      typeof payload.identity.user_email !== "string" ||
      !Array.isArray(payload.identity.scopes) ||
      !payload.identity.scopes.every((scope) => typeof scope === "string")
    ) {
      return {
        source: "error",
        mode: "simulated",
        baseUrl: API_BASE_URL,
        detail: "The TRACEWARDEN API returned an invalid session identity.",
        checkedAt,
      };
    }
    return {
      source: "live",
      mode: "live",
      baseUrl: API_BASE_URL,
      detail:
        "Connected to the TRACEWARDEN API as " +
        payload.identity.role +
        " of " +
        payload.identity.organization_slug +
        ".",
      checkedAt,
      identity: {
        role: payload.identity.role,
        organizationSlug: payload.identity.organization_slug,
        userEmail: payload.identity.user_email,
        scopes: payload.identity.scopes as string[],
      },
    };
  } catch {
    return {
      source: "error",
      mode: "simulated",
      baseUrl: API_BASE_URL,
      detail: "The same-origin TRACEWARDEN API proxy is unreachable.",
      checkedAt,
    };
  }
}

/**
 * The adapter for this session. `null` means there is no permitted data
 * source: a normal session never falls back to demo data.
 */
export function sourceFor(status: ApiStatus | undefined): TracewardenApi | null {
  if (status?.source === "live") return createHttpApi(status.baseUrl);
  if (demoDataAllowed(status)) return MOCK_API;
  return null;
}

/** Age after which a live snapshot is labelled stale instead of live. */
export const STALE_THRESHOLD_MS = 120_000;

/**
 * Downgrade a live source to "stale" when its last successful update is
 * older than STALE_THRESHOLD_MS (or never arrived). Non-live modes pass
 * through unchanged: simulated data is labelled simulated, not stale.
 */
export function withStale(
  source: MetricSource,
  updatedAtMs: number | undefined,
  nowMs: number = Date.now(),
): MetricSource {
  if (source.mode !== "live") return source;
  if (!updatedAtMs || nowMs - updatedAtMs > STALE_THRESHOLD_MS) {
    return { ...source, mode: "stale" };
  }
  return source;
}

export function metricSource(status: ApiStatus | undefined, label: string): MetricSource {
  if (status?.source === "live") {
    return {
      label: "tracewarden-api " + label,
      mode: "live",
      observedFrom: OBSERVATION_WINDOW.from,
      observedTo: status.checkedAt,
    };
  }
  if (demoDataAllowed(status)) {
    return {
      label: label + " (simulated)",
      mode: "simulated",
      observedFrom: OBSERVATION_WINDOW.from,
      observedTo: OBSERVATION_WINDOW.to,
    };
  }
  return {
    label: label + " (unavailable)",
    mode: "unavailable",
    observedFrom: status?.checkedAt ?? OBSERVATION_WINDOW.from,
    observedTo: status?.checkedAt ?? OBSERVATION_WINDOW.to,
  };
}
