"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { utcStamp } from "@/lib/utils";

interface AuditRecord {
  id: string;
  created_at: string;
  updated_at: string;
  actor_user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  outcome: string;
  request_id: string | null;
  detail: Record<string, unknown>;
}

interface AuditPage {
  items: AuditRecord[];
  total: number;
  limit: number;
  offset: number;
}

const LIMIT = 50;

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export function AuditCenterView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const [offset, setOffset] = useState(0);
  const [action, setAction] = useState("");
  const [resourceType, setResourceType] = useState("");
  const [filters, setFilters] = useState({ action: "", resourceType: "" });

  const params = new URLSearchParams({ limit: String(LIMIT), offset: String(offset) });
  if (filters.action) params.set("action", filters.action);
  if (filters.resourceType) params.set("resource_type", filters.resourceType);

  const records = useQuery({
    queryKey: ["audit", apiStatus?.mode, params.toString()],
    enabled: live,
    queryFn: () => liveRequest<AuditPage>(`/v1/audit?${params.toString()}`),
  });

  const rows = records.data?.items ?? [];
  const total = records.data?.total ?? 0;

  return (
    <div>
      <PageHeader
        eyebrow="Organization"
        title="Audit Center"
        description="Every security-relevant action in the organization, with actor, target, request id and outcome. Append-only."
      />
      <OfflineBanner />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/audit")} />
        <span className="ml-auto flex gap-2">
          <Button asChild size="sm" variant="secondary">
            <a href="/api/backend/api/v1/audit/export?format=json" download>
              Export JSON
            </a>
          </Button>
          <Button asChild size="sm" variant="secondary">
            <a href="/api/backend/api/v1/audit/export?format=csv" download>
              Export CSV
            </a>
          </Button>
        </span>
      </div>

      <form
        className="mb-3 flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          setOffset(0);
          setFilters({ action: action.trim(), resourceType: resourceType.trim() });
        }}
      >
        <div className="w-56">
          <label htmlFor="audit-action" className="text-[11px] font-medium text-secondary">Action</label>
          <Input id="audit-action" placeholder="membership.invite" value={action} onChange={(e) => setAction(e.target.value)} />
        </div>
        <div className="w-56">
          <label htmlFor="audit-resource" className="text-[11px] font-medium text-secondary">Resource type</label>
          <Input id="audit-resource" placeholder="membership" value={resourceType} onChange={(e) => setResourceType(e.target.value)} />
        </div>
        <Button type="submit" variant="secondary" disabled={!live}>Filter</Button>
        <Button
          type="button"
          variant="ghost"
          onClick={() => {
            setAction("");
            setResourceType("");
            setFilters({ action: "", resourceType: "" });
            setOffset(0);
          }}
        >
          Reset
        </Button>
      </form>

      {records.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Audit records could not be loaded: {errorText(records.error)}
        </p>
      )}

      <Card>
        <CardHeader>
          <CardTitle>
            Audit log · {total} record{total === 1 ? "" : "s"}
            {total > LIMIT ? ` · showing ${offset + 1}–${Math.min(offset + LIMIT, total)}` : ""}
          </CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Time</TableHead>
                <TableHead>Actor</TableHead>
                <TableHead>Action</TableHead>
                <TableHead>Target</TableHead>
                <TableHead>Request</TableHead>
                <TableHead>Result</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((a) => (
                <TableRow key={a.id} title={JSON.stringify(a.detail)}>
                  <TableCell className="whitespace-nowrap font-mono text-[10.5px] text-muted">{utcStamp(a.created_at)}</TableCell>
                  <TableCell className="font-mono text-[10.5px]">{a.actor_user_id ?? "system"}</TableCell>
                  <TableCell className="font-mono text-[11px]">{a.action}</TableCell>
                  <TableCell className="font-mono text-[11px] text-muted">
                    {a.resource_type}
                    {a.resource_id ? `/${a.resource_id}` : ""}
                  </TableCell>
                  <TableCell className="font-mono text-[10.5px] text-muted">{a.request_id ?? "—"}</TableCell>
                  <TableCell>
                    <span className={a.outcome === "success" ? "text-[11px] text-[color:var(--semantic-verified)]" : "text-[11px] text-[color:var(--semantic-critical)]"}>
                      {a.outcome}
                    </span>
                  </TableCell>
                </TableRow>
              ))}
              {!records.isPending && rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={6} className="py-8 text-center text-[11.5px] text-muted">
                    {live ? "No audit records match." : "Waiting for an API session…"}
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <div className="mt-3 flex items-center gap-2">
        <Button size="sm" variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - LIMIT))}>
          Previous
        </Button>
        <Button size="sm" variant="secondary" disabled={offset + LIMIT >= total} onClick={() => setOffset(offset + LIMIT)}>
          Next
        </Button>
      </div>
    </div>
  );
}
