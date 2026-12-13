"use client";

/**
 * Signature Demo.
 *
 * This page never presents a simulated chain action as real. It does two
 * things:
 *   1. Lists the workspace's real ingested traces (GET /v1/traces) and, for a
 *      selected one, the stored events (GET /v1/traces/{id}).
 *   2. Explains, with a clearly-labelled SYNTHETIC example, how a miner
 *      response is verified and scored. The example is arithmetic shown for
 *      illustration only; it is never submitted and no chain transaction is
 *      claimed.
 */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { FlaskConical, Info } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { utcStamp } from "@/lib/utils";
import { DEFAULT_SCORING_WEIGHTS } from "@tracewarden/shared-types";
import { cn } from "@/lib/utils";

interface TraceRow {
  id: string;
  trace_id: string;
  source_system: string;
  submitted_at: string;
  event_count: number;
}

interface TracePage {
  items: TraceRow[];
  total: number;
}

interface TraceDetail extends TraceRow {
  schema_version: string;
  events: { event_id: string; actor: string; action: string; tool: string | null; execution_result: string; timestamp: string }[];
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

/**
 * Clearly synthetic worked example. The numbers are chosen to show the
 * arithmetic; they are not a recorded run and not a chain submission.
 */
const EXAMPLE_COMPONENTS = {
  detection: 0.80,
  evidence: 0.60,
  remediation: 0.50,
  calibration: 0.70,
  false_positive: 0.90,
  latency_reliability: 0.85,
} as const;

const EXAMPLE_WEIGHTED = Object.entries(EXAMPLE_COMPONENTS).reduce(
  (sum, [key, value]) => sum + value * DEFAULT_SCORING_WEIGHTS[key as keyof typeof DEFAULT_SCORING_WEIGHTS],
  0,
);

export default function SignatureDemoPage() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const traces = useQuery({
    queryKey: ["traces", apiStatus?.mode, "signature-demo"],
    enabled: live,
    queryFn: () => liveRequest<TracePage>("/v1/traces?limit=25"),
  });
  const rows = traces.data?.items ?? [];
  const selected = rows.find((t) => t.id === selectedId) ?? rows[0] ?? null;
  const detail = useQuery({
    queryKey: ["trace-detail", apiStatus?.mode, "signature-demo", selected?.id],
    enabled: live && Boolean(selected?.id),
    queryFn: () => liveRequest<TraceDetail>(`/v1/traces/${selected?.id}`),
  });

  return (
    <div>
      <PageHeader
        eyebrow="Research"
        title="Signature Demo"
        description="How a miner response is verified and scored, illustrated on a labelled synthetic example, next to the real traces this workspace has ingested. No chain transaction is performed or simulated here."
      />
      <OfflineBanner />

      <div className="mb-4 flex flex-wrap items-center gap-2 text-[11px] text-muted">
        <FlaskConical className="h-3.5 w-3.5" aria-hidden />
        Illustration only: the worked example below is synthetic and never submitted.
      </div>

      <Card className="mb-4">
        <CardHeader>
          <div>
            <CardTitle>Verification and scoring algorithm</CardTitle>
            <CardDescription>
              Evidence references in a miner response are resolved against the trace. Unresolved references lower the
              evidence score. Component scores are combined with the versioned scoring weights.
            </CardDescription>
          </div>
          <Badge className="border-[color:var(--semantic-medium)]/40 text-[color:var(--semantic-medium)]">
            <Info className="h-2.5 w-2.5" aria-hidden /> synthetic example
          </Badge>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Component</TableHead>
                <TableHead>Example score</TableHead>
                <TableHead>Weight</TableHead>
                <TableHead>Weighted</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {Object.entries(EXAMPLE_COMPONENTS).map(([key, value]) => {
                const weight = DEFAULT_SCORING_WEIGHTS[key as keyof typeof DEFAULT_SCORING_WEIGHTS];
                return (
                  <TableRow key={key}>
                    <TableCell className="text-[11.5px] capitalize">{key.replace(/_/g, " ")}</TableCell>
                    <TableCell className="tabular">{value.toFixed(3)}</TableCell>
                    <TableCell className="tabular">{weight.toFixed(2)}</TableCell>
                    <TableCell className="tabular">{(value * weight).toFixed(4)}</TableCell>
                  </TableRow>
                );
              })}
              <TableRow>
                <TableCell className="font-medium">Composite</TableCell>
                <TableCell />
                <TableCell className="tabular">{Object.values(DEFAULT_SCORING_WEIGHTS).reduce((a, b) => a + b, 0).toFixed(2)}</TableCell>
                <TableCell className="font-mono tabular">{EXAMPLE_WEIGHTED.toFixed(4)}</TableCell>
              </TableRow>
            </TableBody>
          </Table>
          <p className="mt-2 text-[11px] text-muted">
            Evidence check: a response citing N references, of which K resolve, contributes K/N to the evidence component.
            A response that cites no resolvable evidence scores 0 on that component and is marked unsupported.
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>Real traces in this workspace</CardTitle>
            <CardDescription>Read from the API. Select a trace to see its stored events.</CardDescription>
          </div>
          <SourceLabel source={metricSource(apiStatus, "/api/v1/traces")} />
        </CardHeader>
        <CardContent className="p-0">
          {traces.isError && (
            <p className="px-4 py-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
              Traces could not be loaded: {errorText(traces.error)}
            </p>
          )}
          <div className="max-h-[280px] overflow-y-auto">
            <Table className="rounded-none border-0">
              <TableHeader>
                <TableRow>
                  <TableHead>Trace</TableHead>
                  <TableHead>Source</TableHead>
                  <TableHead>Events</TableHead>
                  <TableHead>Submitted</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((t) => (
                  <TableRow key={t.id} className={cn(t.id === selected?.id && "bg-obsidian-800/40")}>
                    <TableCell className="font-mono text-[11px]">
                      <button
                        type="button"
                        onClick={() => setSelectedId(t.id)}
                        aria-pressed={t.id === selected?.id}
                        className="text-left hover:text-signal focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal"
                      >
                        {t.trace_id}
                      </button>
                    </TableCell>
                    <TableCell className="text-[11.5px] text-muted">{t.source_system}</TableCell>
                    <TableCell className="tabular">{t.event_count}</TableCell>
                    <TableCell className="whitespace-nowrap text-[11px] text-muted">{utcStamp(t.submitted_at)}</TableCell>
                  </TableRow>
                ))}
                {!traces.isPending && rows.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={4} className="py-8 text-center text-[11.5px] text-muted">
                      {live ? "No traces have been ingested in this workspace yet." : "Waiting for an API session…"}
                    </TableCell>
                  </TableRow>
                )}
                {traces.isPending && (
                  <TableRow>
                    <TableCell colSpan={4} className="py-8 text-center text-[11.5px] text-muted" role="status">
                      Loading traces…
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </div>
          {selected && (
            <div className="border-t border-hairline px-4 py-3">
              {detail.isError ? (
                <p className="text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
                  Trace detail is unavailable. {errorText(detail.error)}
                </p>
              ) : detail.isPending ? (
                <p className="text-[11.5px] text-muted" role="status">Loading trace detail…</p>
              ) : detail.data ? (
                <>
                  <p className="mb-2 text-[11px] text-muted">
                    <span className="font-mono">{detail.data.trace_id}</span> · schema {detail.data.schema_version} · {detail.data.events.length} events
                  </p>
                  <ol className="space-y-1">
                    {detail.data.events.map((e) => (
                      <li key={e.event_id} className="flex flex-wrap items-baseline gap-x-2 border-b border-hairline py-1 text-[11.5px] last:border-0">
                        <span className="font-mono text-[10.5px] text-muted">{e.event_id}</span>
                        <span className="font-medium">{e.action}</span>
                        <span className="text-muted">{e.actor}</span>
                        {e.tool && <span className="rounded-sm bg-obsidian-700 px-1 font-mono text-[10px]">{e.tool}</span>}
                        <span className="ml-auto text-[10.5px] uppercase text-muted">{e.execution_result}</span>
                      </li>
                    ))}
                  </ol>
                </>
              ) : null}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
