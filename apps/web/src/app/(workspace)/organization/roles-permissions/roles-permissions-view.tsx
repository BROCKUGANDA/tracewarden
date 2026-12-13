"use client";

import { useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";

interface Role {
  slug: string;
  name: string;
  description: string;
  rank: number;
  members: number;
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export function RolesPermissionsView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const roles = useQuery({
    queryKey: ["roles", apiStatus?.mode],
    enabled: live,
    queryFn: () => liveRequest<Role[]>("/v1/organizations/current/roles"),
  });

  const rows = [...(roles.data ?? [])].sort((a, b) => b.rank - a.rank);

  return (
    <div>
      <PageHeader
        eyebrow="Organization"
        title="Roles & Permissions"
        description="The fixed role catalog for this organization, with membership counts. Route permissions are enforced by the API, not by this page."
      />
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/organizations/current/roles")} />
      </div>

      {roles.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Roles could not be loaded: {errorText(roles.error)}
        </p>
      )}

      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {rows.map((r) => (
          <Card key={r.slug}>
            <CardHeader>
              <div>
                <CardTitle className="capitalize">{r.name || r.slug}</CardTitle>
                <CardDescription>{r.description || "No description."}</CardDescription>
              </div>
              <span className="text-[11px] text-muted">
                {r.members} member{r.members === 1 ? "" : "s"}
              </span>
            </CardHeader>
            <CardContent className="flex flex-wrap items-center gap-2 text-[11px]">
              <span className="rounded-sm border border-hairline px-1.5 py-px font-mono text-[10.5px] text-muted">
                {r.slug}
              </span>
              <span className="text-muted">rank {r.rank}</span>
            </CardContent>
          </Card>
        ))}
        {!roles.isPending && rows.length === 0 && (
          <Card className="md:col-span-2 xl:col-span-3">
            <CardContent className="py-8 text-center text-[12px] text-muted">
              {live ? "The API returned no roles." : "Waiting for an API session…"}
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
