"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { KeyRound, ShieldCheck } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { relativeTime, utcStamp } from "@/lib/utils";
import { useSessionStore } from "@/stores/session";

interface Credential {
  id: string;
  created_at: string;
  name: string;
  prefix: string;
  scopes: string[];
  last_used_at: string | null;
  expires_at: string | null;
  revoked_at: string | null;
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

function credentialStatus(c: Credential): string {
  if (c.revoked_at) return "revoked";
  if (c.expires_at && Date.parse(c.expires_at) <= Date.now()) return "expired";
  return "active";
}

export function SecurityView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const session = useSessionStore((s) => s.session);

  const credentials = useQuery({
    queryKey: ["credentials", apiStatus?.mode, "security"],
    enabled: live,
    queryFn: () => liveRequest<Credential[]>("/v1/api-credentials"),
  });

  const rows = credentials.data ?? [];

  return (
    <div>
      <PageHeader
        eyebrow="Settings"
        title="Security"
        description="The verified identity behind this session and the API credentials that can reach this workspace."
      />
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/auth/session + /api/v1/api-credentials")} />
      </div>

      <div className="grid max-w-4xl gap-3">
        <Card>
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-[color:var(--semantic-verified)]" aria-hidden /> Current session
              </CardTitle>
              <CardDescription>
                Verified by the API at sign-in; the credential itself stays in an encrypted HttpOnly cookie.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-1 text-[12px]">
            {session ? (
              <>
                {[
                  ["Email", session.identity.userEmail],
                  ["Organization", session.user.organization],
                  ["Role", session.role],
                  ["Scopes", session.identity.scopes.join(", ") || "none"],
                  ["Expires", `${utcStamp(new Date(session.expiresAt).toISOString())} (${relativeTime(new Date(session.expiresAt).toISOString())})`],
                ].map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-3 border-b border-hairline py-1 last:border-0">
                    <span className="text-muted">{k}</span>
                    <span className="max-w-[70%] truncate text-right font-mono text-[11px]" title={v}>
                      {v}
                    </span>
                  </div>
                ))}
              </>
            ) : (
              <p className="text-muted">No browser session.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                <KeyRound className="h-4 w-4" aria-hidden /> API credentials
              </CardTitle>
              <CardDescription>
                Keys that can reach this workspace. Create and revoke them on the{" "}
                <Link className="text-signal hover:underline" href="/developers/api-credentials">
                  API Credentials
                </Link>{" "}
                page.
              </CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm">
              <Link href="/developers/api-credentials">Manage</Link>
            </Button>
          </CardHeader>
          <CardContent className="space-y-1.5 p-2">
            {rows.map((c) => (
              <div key={c.id} className="flex flex-wrap items-center gap-2 rounded-md border border-hairline px-2.5 py-2 text-[12px]">
                <span className="font-medium">{c.name}</span>
                <span className="font-mono text-[10.5px] text-muted">{c.prefix}…</span>
                <Badge>{credentialStatus(c)}</Badge>
                <span className="text-[10.5px] text-muted">
                  {c.last_used_at ? `last used ${relativeTime(c.last_used_at)}` : "never used"}
                </span>
                <span className="ml-auto text-[10.5px] text-muted" title={utcStamp(c.created_at)}>
                  created {relativeTime(c.created_at)}
                </span>
              </div>
            ))}
            {!credentials.isPending && rows.length === 0 && (
              <p className="px-2 py-3 text-[11.5px] text-muted">
                {live ? "No credentials exist in this workspace." : "Waiting for an API session…"}
              </p>
            )}
            {credentials.isError && (
              <p className="px-2 py-1 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
                Credentials could not be loaded: {errorText(credentials.error)}
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Multi-factor authentication</CardTitle>
              <CardDescription>
                The API does not implement MFA: access is an API key (optionally via an OIDC SSO
                identity provider). Protect the key like a password and revoke it if exposed.
              </CardDescription>
            </div>
            <span className="rounded-sm border border-[color:var(--semantic-medium)]/40 px-2 py-0.5 text-[10.5px] text-[color:var(--semantic-medium)]">
              not available
            </span>
          </CardHeader>
        </Card>
      </div>
    </div>
  );
}
