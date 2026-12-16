"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Loader2, RefreshCw } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { TraceWorkspace } from "@/components/trace/trace-workspace";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { relativeTime, shortKey, utcStamp } from "@/lib/utils";
import { cn } from "@/lib/utils";

interface TraceRow {
  id: string;
  trace_id: string;
  schema_version: string;
  source_system: string;
  project_id: string | null;
  environment_id: string | null;
  agent_id: string | null;
  submitted_at: string;
  received_at: string;
  event_count: number;
}

interface TracePage {
  items: TraceRow[];
  total: number;
}

interface TraceDetail extends TraceRow {
  events: {
    event_id: string;
    trace_id: string;
    parent_event_id: string | null;
    timestamp: string;
    actor: string;
    action: string;
    tool: string | null;
    resource: string | null;
    permission_context: string | null;
    input_ref: string | null;
    output_ref: string | null;
    execution_result: "success" | "failure" | "denied" | "partial" | "unknown";
    source_system: string;
    integrity_hash: string | null;
    data_classification: "public" | "internal" | "confidential" | "restricted";
  }[];
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export default function LiveInvestigationPage() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const traces = useQuery({
    queryKey: ["traces", apiStatus?.mode, "live-investigation"],
    enabled: live,
    queryFn: () => liveRequest<TracePage>("/v1/traces?limit=50"),
    refetchInterval: live ? 15_000 : false,
  });
  const rows = traces.data?.items ?? [];
  const selected = rows.find((t) => t.id === selectedId) ?? rows[0] ?? null;

  const detail = useQuery({
    queryKey: ["trace-detail", apiStatus?.mode, selected?.id],
    enabled: live && Boolean(selected?.id),
    queryFn: () => liveRequest<TraceDetail>(`/v1/traces/${selected?.id}`),
  });

  const trace = useMemo(() => {
    if (!detail.data) return null;
    return {
      trace_id: detail.data.trace_id,
      schema_version: detail.data.schema_version,
      source_system: detail.data.source_system,
      submitted_at: detail.data.submitted_at,
      events: detail.data.events,
    };
  }, [detail.data]);

  return (
    <div>
      <PageHeader
        eyebrow="Investigate"
        title="Live Investigation"
        description="Follow a real ingested trace: pick a trace record, then inspect its events across timeline, agent graph and tool views. Everything shown is read from the API."
      />
      <OfflineBanner />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/traces")} />
        <Button size="sm" variant="ghost" onClick={() => void traces.refetch()} disabled={!live || traces.isFetching} aria-label="Refresh traces">
          <RefreshCw className={cn("h-3.5 w-3.5", traces.isFetching && "animate-spin")} aria-hidden /> Refresh
        </Button>
      </div>

      {traces.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Traces could not be loaded: {errorText(traces.error)}
        </p>
      )}

      <div className="grid gap-3 lg:grid-cols-[320px_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <CardTitle>Trace records</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5 p-2">
            {rows.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setSelectedId(t.id)}
                aria-pressed={selected?.id === t.id}
                className={cn(
                  "w-full rounded-md border px-2.5 py-2 text-left",
                  t.id === selected?.id ? "border-signal/40 bg-obsidian-800/60" : "border-transparent hover:bg-obsidian-800/40",
                )}
              >
                <div className="flex items-center justify-between gap-2 text-[12px]">
                  <span className="truncate font-mono text-[10.5px] text-muted">{t.trace_id}</span>
                  <span className="shrink-0 rounded-sm border border-hairline px-1 py-px text-[10px] text-muted">{t.event_count} ev</span>
                </div>
                <p className="mt-0.5 text-[11px] text-muted">
                  {t.source_system} · {relativeTime(t.submitted_at)}
                </p>
              </button>
            ))}
            {traces.isPending && (
              <p className="flex items-center gap-2 px-2 py-3 text-[11.5px] text-muted" role="status">
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden /> Loading traces…
              </p>
            )}
            {!traces.isPending && rows.length === 0 && (
              <p className="px-2 py-3 text-[11.5px] text-muted">
                {live ? "No traces are available in this workspace." : "Waiting for an API session…"}
              </p>
            )}
          </CardContent>
        </Card>

        <div className="min-w-0 space-y-3">
          {selected && detail.data && (
            <p className="text-[11px] text-muted">
              record <span className="font-mono">{selected.id}</span> · submitted {utcStamp(selected.submitted_at)} · source {selected.source_system}
              {selected.agent_id ? ` · agent ${shortKey(selected.agent_id, 6, 4)}` : ""}
            </p>
          )}
          {selected && detail.isPending && (
            <Card>
              <CardContent className="py-8 text-center text-[12px] text-muted" role="status">Loading trace detail…</CardContent>
            </Card>
          )}
          {selected && detail.isError && (
            <Card>
              <CardContent className="py-8 text-center text-[12px] text-[color:var(--semantic-high)]" role="alert">
                Trace detail is unavailable. {errorText(detail.error)}
              </CardContent>
            </Card>
          )}
          {trace ? (
            <TraceWorkspace trace={trace} suspiciousIds={[]} isDemo={false} traceRecordId={selected?.id} />
          ) : (
            !selected && (
              <Card>
                <CardContent className="py-8 text-center text-[12px] text-muted" role="status">
                  {live ? "Select a trace record to inspect its events." : "Checking the API session…"}
                </CardContent>
              </Card>
            )
          )}
        </div>
      </div>

      {selected && (
        <Card className="mt-3">
          <CardHeader>
            <CardTitle>Event index</CardTitle>
            <CardDescription>Every event in the selected trace, in submission order.</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            <Table className="rounded-none border-0">
              <TableHeader>
                <TableRow>
                  <TableHead>Event</TableHead>
                  <TableHead>Actor</TableHead>
                  <TableHead>Action</TableHead>
                  <TableHead>Tool</TableHead>
                  <TableHead>Result</TableHead>
                  <TableHead>Timestamp</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(detail.data?.events ?? []).map((e) => (
                  <TableRow key={e.event_id}>
                    <TableCell className="font-mono text-[10.5px]">{e.event_id}</TableCell>
                    <TableCell className="text-[11.5px]">{e.actor}</TableCell>
                    <TableCell className="text-[11.5px]">{e.action}</TableCell>
                    <TableCell className="text-[11.5px]">{e.tool ?? "—"}</TableCell>
                    <TableCell className="text-[11.5px]">{e.execution_result}</TableCell>
                    <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{utcStamp(e.timestamp)}</TableCell>
                  </TableRow>
                ))}
                {!detail.isPending && (detail.data?.events ?? []).length === 0 && (
                  <TableRow>
                    <TableCell colSpan={6} className="py-6 text-center text-[11.5px] text-muted">
                      This trace has no stored events.
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
