import { NextRequest, NextResponse } from "next/server";
import {
  API_SESSION_COOKIE,
  apiOrigin,
  isSameOriginRequest,
  openApiCredential,
  readBoundedBody,
} from "@/lib/server/api-session";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const MAX_BODY_BYTES = 10 * 1024 * 1024;
const UPSTREAM_TIMEOUT_MS = 30_000;
const FORWARDED_REQUEST_HEADERS = ["accept", "content-type", "idempotency-key", "x-request-id"];
const FORWARDED_RESPONSE_HEADERS = [
  "content-type",
  "retry-after",
  "x-ratelimit-limit",
  "x-ratelimit-remaining",
  "x-request-id",
];

type RouteContext = { params: Promise<{ path: string[] }> };

function reply(body: unknown, status: number): NextResponse {
  return NextResponse.json(body, {
    status,
    headers: { "Cache-Control": "no-store", Pragma: "no-cache" },
  });
}

function expireCookie(response: NextResponse): NextResponse {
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

async function relay(request: NextRequest, context: RouteContext): Promise<NextResponse> {
  if (request.method !== "GET" && !isSameOriginRequest(request)) {
    return reply({ error: "same_origin_required" }, 403);
  }

  const { path } = await context.params;
  if (!Array.isArray(path) || path.length === 0) {
    return reply({ error: "api_route_not_found" }, 404);
  }

  const apiPath = path[0] === "api" ? path : ["api", ...path];
  if (apiPath[0] !== "api" || apiPath[1] !== "v1") {
    return reply({ error: "api_route_not_found" }, 404);
  }

  // The public workspace access-request form posts here before any session
  // exists. Only that exact POST is public; origin/body guards above and
  // below still apply, and no credential is forwarded for it.
  const isPublicAccessRequest =
    request.method === "POST" && apiPath.join("/") === "api/v1/access-requests";

  let apiKey: string | null = null;
  if (!isPublicAccessRequest) {
    try {
      apiKey = openApiCredential(request.cookies.get(API_SESSION_COOKIE)?.value);
    } catch {
      return reply({ error: "session_encryption_unavailable" }, 503);
    }
    if (!apiKey) return expireCookie(reply({ error: "api_session_required" }, 401));
  }

  let body: Uint8Array | undefined;
  if (request.method !== "GET" && request.method !== "HEAD") {
    const bytes = await readBoundedBody(request, MAX_BODY_BYTES);
    if (bytes === null) return reply({ error: "request_too_large" }, 413);
    body = bytes;
  }

  const headers = new Headers();
  for (const name of FORWARDED_REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value !== null) headers.set(name, value);
  }
  if (apiKey) headers.set("authorization", "Bearer " + apiKey);

  let target: URL;
  try {
    target = new URL(
      "/" + apiPath.map((segment) => encodeURIComponent(segment)).join("/"),
      apiOrigin(),
    );
    target.search = new URL(request.url).search;
  } catch {
    return reply({ error: "api_service_not_configured" }, 503);
  }

  let upstream: Response;
 try {
    const upstreamRequest: RequestInit = {
      method: request.method,
      headers,
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
    };
    if (body !== undefined) {
      const bodyBuffer = new ArrayBuffer(body.byteLength);
      new Uint8Array(bodyBuffer).set(body);
      upstreamRequest.body = bodyBuffer;
    }
    upstream = await fetch(target, upstreamRequest);
  } catch (error) {
    if (error instanceof Error && error.name === "TimeoutError") {
      return reply({ error: "upstream_timeout" }, 504);
    }
    return reply({ error: "api_service_unavailable" }, 503);
  }

  if (upstream.status >= 300 && upstream.status < 400) {
    return reply({ error: "unexpected_api_redirect" }, 502);
  }

  const responseHeaders = new Headers({
    "Cache-Control": "no-store",
    Pragma: "no-cache",
  });
  for (const name of FORWARDED_RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value !== null) responseHeaders.set(name, value);
  }
  const response = new NextResponse(upstream.body, {
    status: upstream.status,
    headers: responseHeaders,
  });
  if (upstream.status === 401) expireCookie(response);
  return response;
}

export function GET(request: NextRequest, context: RouteContext): Promise<NextResponse> {
  return relay(request, context);
}

export function POST(request: NextRequest, context: RouteContext): Promise<NextResponse> {
  return relay(request, context);
}

export function PUT(request: NextRequest, context: RouteContext): Promise<NextResponse> {
  return relay(request, context);
}

export function PATCH(request: NextRequest, context: RouteContext): Promise<NextResponse> {
  return relay(request, context);
}

export function DELETE(request: NextRequest, context: RouteContext): Promise<NextResponse> {
  return relay(request, context);
}
