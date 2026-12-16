"use client";

import { useState } from "react";
import { TraceWorkspace } from "@/components/trace/trace-workspace";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { SeverityBadge } from "@/components/ui/badge";
import { OBSERVATION_WINDOW, TRACE_SUMMARIES, demoSuspiciousEventIds } from "@/lib/api";
import { demoDataAllowed, metricSource } from "@/lib/api-source";
import { useApiStatus, useTrace, useTraces } from "@/lib/use-api";
import { OfflineBanner } from "@/components/data/offline-banner";
import { SourceLabel } from "@/components/data/source-label";
import { relativeTime } from "@/lib/utils";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function TraceExplorerView() {
  const apiStatus = useApiStatus();
  const traces = useTraces(apiStatus);
  const [selectedTraceId, setSelectedTraceId] = useState<string | null>(null);
  const rows = traces.data?.items ?? (demoDataAllowed(apiStatus) ? TRACE_SUMMARIES : []);
  const selected = rows.find((trace) => trace.traceId === selectedTraceId) ?? null;
  const usingDemo = Boolean(traces.data?.isFallback) && demoDataAllowed(apiStatus);
  const detail = useTrace(
    apiStatus,
    selected?.traceId ?? null,
    selected?.recordId,
    usingDemo,
  );
  const source = traces.data?.isFallback
    ? {
        ...metricSource(apiStatus, "trace fallback"),
        label: "API request failed; showing demo traces",
        mode: "simulated" as const,
      }
    : metricSource(apiStatus, "/api/v1/traces");
  return (
    <div>
      <OfflineBanner />

      <Card className="mb-4">
        <CardHeader>
          <CardTitle>Recent traces</CardTitle>
          <SourceLabel source={source} />
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Trace</TableHead>
                <TableHead>Source</TableHead>
                <TableHead>Events</TableHead>
                <TableHead>Suspicious</TableHead>
                <TableHead>Findings</TableHead>
                <TableHead>Max severity</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Submitted</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((t) => (
                <TableRow key={t.recordId ?? t.traceId}>
                  <TableCell className="font-mono text-[11px]">
                    <button
                      type="button"
                      onClick={() => setSelectedTraceId(t.traceId)}
                      aria-pressed={selectedTraceId === t.traceId}
                      aria-label={`Inspect trace ${t.traceId}`}
                      className="text-left hover:text-signal focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal"
                    >
                      {t.traceId}
                    </button>
                  </TableCell>
                  <TableCell className="text-[11.5px] text-muted">{t.sourceSystem}</TableCell>
                  <TableCell className="tabular">{t.eventCount}</TableCell>
                  <TableCell className="tabular">{t.suspiciousCount ?? <span title="Not supplied by the trace API">—</span>}</TableCell>
                  <TableCell className="tabular">{t.findings ?? <span title="Not supplied by the trace API">—</span>}</TableCell>
                  <TableCell>
                    {t.severity ? <SeverityBadge severity={t.severity} /> : <span className="text-[11px] text-muted">Not reported</span>}
                  </TableCell>
                  <TableCell className="text-[11.5px] capitalize text-muted">{t.status === "unknown" ? "Not reported" : t.status.replace(/_/g, " ")}</TableCell>
                  <TableCell className="whitespace-nowrap text-[11px] text-muted">{relativeTime(t.submittedAt)}</TableCell>
                </TableRow>
              ))}
              {traces.isLoading && rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={8} className="py-8 text-center text-muted" role="status">
                    Loading traces…
                  </TableCell>
                </TableRow>
              )}
              {!traces.isLoading && rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={8} className="py-8 text-center text-muted">
                    {apiStatus?.source === "live" ? "No traces are available in this workspace." : "Checking the API session…"}
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {traces.data?.isFallback && (
        <p className="mb-3 text-[11px] text-[color:var(--semantic-medium)]" role="status">
          {traces.data.detail}
        </p>
      )}
      {!selected && (
        <Card className="mt-4">
          <CardContent className="py-8 text-center text-[12px] text-muted" role="status">
            Select a trace to inspect its events and available evidence.
          </CardContent>
        </Card>
      )}
      {selected && detail.isLoading && (
        <Card className="mt-4"><CardContent className="py-8 text-center text-[12px] text-muted" role="status">Loading trace detail…</CardContent></Card>
      )}
      {selected && detail.isError && (
        <Card className="mt-4"><CardContent className="py-8 text-center text-[12px] text-[color:var(--semantic-high)]" role="alert">Trace detail is unavailable. {detail.error instanceof Error ? detail.error.message : "The API returned an error."}</CardContent></Card>
      )}
      {selected && !usingDemo && !selected.recordId && (
        <Card className="mt-4"><CardContent className="py-8 text-center text-[12px] text-[color:var(--semantic-high)]" role="alert">This trace has no database record ID, so detail cannot be loaded.</CardContent></Card>
      )}
      {detail.data && (
        <div className="mt-4">
          <SourceLabel
            source={usingDemo
              ? { label: "trace detail fixture", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }
              : metricSource(apiStatus, "/api/v1/traces/{record_id}")}
          />
          <div className="mt-2">
            <TraceWorkspace
              trace={detail.data}
              suspiciousIds={usingDemo ? demoSuspiciousEventIds : []}
              isDemo={usingDemo}
              traceRecordId={selected?.recordId}
            />
          </div>
        </div>
      )}
    </div>
  );
}
