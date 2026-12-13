import { NextRequest, NextResponse } from "next/server";
import {
  API_SESSION_COOKIE,
  API_SESSION_TTL_SECONDS,
  isSameOriginRequest,
  sealApiCredential,
} from "@/lib/server/api-session";
import { fetchIdentity, identityResponse } from "@/lib/server/api-identity";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function reply(body: unknown, status = 200): NextResponse {
  return NextResponse.json(body, {
    status,
    headers: { "Cache-Control": "no-store", Pragma: "no-cache" },
  });
}

/**
 * One-click demo workspace for judges.
 *
 * Signs in with the shared demo credential held only in the server
 * environment (`TRACEWARDEN_DEMO_API_KEY`): nothing secret reaches the
 * browser, and the endpoint is unavailable (503) unless the deployment
 * configured it. The demo credential is a real trial tenant, so every call is
 * a real API call; the session additionally carries the web-side `demo`
 * marker, which is what lets the clearly-labeled fixture views render.
 */
export async function POST(request: NextRequest): Promise<NextResponse> {
  if (!isSameOriginRequest(request)) {
    return reply({ error: "same_origin_required" }, 403);
  }
  const apiKey = process.env.TRACEWARDEN_DEMO_API_KEY?.trim();
  if (!apiKey) {
    return reply({ error: "demo_unavailable" }, 503);
  }

  let sealed: string;
  try {
    sealed = sealApiCredential(apiKey);
  } catch {
    return reply({ error: "session_encryption_unavailable" }, 503);
  }

  let upstream: Response;
  try {
    upstream = await fetchIdentity(apiKey);
  } catch {
    return reply({ error: "identity_service_unavailable" }, 503);
  }
  if (upstream.status === 401) return reply({ error: "invalid_api_credential" }, 401);
  if (upstream.status === 403) return reply({ error: "workspace_access_denied" }, 403);
  if (!upstream.ok) return reply({ error: "identity_service_unavailable" }, 503);

  const identity = await identityResponse(upstream);
  if (!identity) return reply({ error: "invalid_identity_response" }, 502);

  const response = reply({
    identity: {
      ...identity,
      scopes: [...new Set([...identity.scopes, "demo"])],
    },
  });
  response.cookies.set(API_SESSION_COOKIE, sealed, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "strict",
    path: "/api",
    maxAge: API_SESSION_TTL_SECONDS,
  });
  return response;
}
