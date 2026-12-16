import { NextResponse } from "next/server";
import { apiOrigin } from "@/lib/server/api-session";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

/**
 * Public transparency proxy: forwards to the API's unauthenticated
 * /api/v1/public/transparency endpoint server-side (the browser never
 * needs a session for this surface). Upstream failures are reported as
 * 502 problem+json, never as fabricated metrics.
 */
export async function GET(): Promise<NextResponse> {
  let target: string;
  try {
    target = new URL("/api/v1/public/transparency", apiOrigin()).toString();
  } catch {
    return NextResponse.json(
      { code: "api-not-configured", title: "API not configured", status: 503 },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
  try {
    const upstream = await fetch(target, {
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.timeout(10_000),
      headers: { Accept: "application/json" },
    });
    const body = await upstream.text();
    return new NextResponse(body, {
      status: upstream.status,
      headers: {
        "Content-Type": upstream.headers.get("content-type") ?? "application/json",
        "Cache-Control": "public, max-age=60",
      },
    });
  } catch {
    return NextResponse.json(
      { code: "transparency-unavailable", title: "Transparency data unavailable", status: 502 },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  }
}
