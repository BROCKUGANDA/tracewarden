import { NextRequest, NextResponse } from "next/server";
import {
  API_SESSION_COOKIE,
  API_SESSION_TTL_SECONDS,
  isSameOriginRequest,
  openApiCredential,
  readBoundedBody,
  sealApiCredential,
} from "@/lib/server/api-session";
import {
  fetchIdentity,
  identityResponse,
  type ApiIdentityResponse,
} from "@/lib/server/api-identity";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const MAX_LOGIN_BODY_BYTES = 4096;

function reply(body: unknown, status = 200): NextResponse {
  return NextResponse.json(body, {
    status,
    headers: { "Cache-Control": "no-store", Pragma: "no-cache" },
  });
}

function clearCookie(response: NextResponse): NextResponse {
  response.cookies.set(API_SESSION_COOKIE, "", {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "strict",
    path: "/api",
    maxAge: 0,
    expires: new Date(0),
  });
  return response;
}

export async function POST(request: NextRequest): Promise<NextResponse> {
  if (!isSameOriginRequest(request)) {
    return reply({ error: "same_origin_required" }, 403);
  }

  const bytes = await readBoundedBody(request, MAX_LOGIN_BODY_BYTES);
  if (bytes === null) return reply({ error: "request_too_large" }, 413);

  let input: unknown;
  try {
    input = JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    return reply({ error: "invalid_json" }, 400);
  }

  if (typeof input !== "object" || input === null || !("apiKey" in input)) {
    return reply({ error: "api_credential_required" }, 400);
  }
  const apiKey = (input as { apiKey?: unknown }).apiKey;
  if (
    typeof apiKey !== "string" ||
    apiKey.length === 0 ||
    apiKey.length > 1024 ||
    apiKey !== apiKey.trim() ||
    Array.from(apiKey).some((character) => {
      const code = character.charCodeAt(0);
      return code < 33 || code > 126;
    })
  ) {
    return reply({ error: "invalid_api_credential" }, 400);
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

  const response = reply({ identity });
  response.cookies.set(API_SESSION_COOKIE, sealed, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "strict",
    path: "/api",
    maxAge: API_SESSION_TTL_SECONDS,
  });
  return response;
}

export async function GET(request: NextRequest): Promise<NextResponse> {
  let apiKey: string | null;
  try {
    apiKey = openApiCredential(request.cookies.get(API_SESSION_COOKIE)?.value);
  } catch {
    return clearCookie(reply({ error: "session_encryption_unavailable" }, 503));
  }

  if (!apiKey) {
    return clearCookie(reply({ error: "api_session_required" }, 401));
  }

  let upstream: Response;
  try {
    upstream = await fetchIdentity(apiKey);
  } catch {
    return reply({ error: "identity_service_unavailable" }, 503);
  }

  if (upstream.status === 401) {
    return clearCookie(reply({ error: "api_session_expired" }, 401));
  }
  if (upstream.status === 403) {
    return reply({ error: "workspace_access_denied" }, 403);
  }
  if (!upstream.ok) return reply({ error: "identity_service_unavailable" }, 503);

  const identity = await identityResponse(upstream);
  if (!identity) return reply({ error: "invalid_identity_response" }, 502);
  return reply({ identity });
}

export async function DELETE(request: NextRequest): Promise<NextResponse> {
  if (!isSameOriginRequest(request)) {
    return reply({ error: "same_origin_required" }, 403);
  }
  return clearCookie(reply({ signedOut: true }));
}
