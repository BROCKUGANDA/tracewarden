"use client";

import Link from "next/link";
import { TraceWorkspace } from "@/components/trace/trace-workspace";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { SeverityBadge } from "@/components/ui/badge";
import { demoSuspiciousEventIds, demoTrace } from "@/lib/api";
import { metricSource } from "@/lib/api-source";
import { useApiStatus, useTraces } from "@/lib/use-api";
import { OfflineBanner } from "@/components/data/offline-banner";
import { SourceLabel } from "@/components/data/source-label";
import { relativeTime } from "@/lib/utils";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function TraceExplorerView() {
  const apiStatus = useApiStatus();
  const traces = useTraces(apiStatus);
  const rows = traces.data?.items ?? [];
  return (
    <div>
      <OfflineBanner />

      <Card className="mb-4">
        <CardHeader>
          <CardTitle>Recent traces</CardTitle>
          <SourceLabel source={metricSource(apiStatus, "/api/v1/traces")} />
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
                <TableRow key={t.traceId}>
                  <TableCell className="font-mono text-[11px]">
                    {t.traceId === demoTrace.trace_id ? <span className="text-signal">{t.traceId}</span> : <Link href="/investigate/trace-explorer" className="hover:text-signal">{t.traceId}</Link>}
                  </TableCell>
                  <TableCell className="text-[11.5px] text-muted">{t.sourceSystem}</TableCell>
                  <TableCell className="tabular">{t.eventCount}</TableCell>
                  <TableCell className="tabular">{t.suspiciousCount}</TableCell>
                  <TableCell className="tabular">{t.findings}</TableCell>
                  <TableCell>
                    <SeverityBadge severity={t.severity} />
                  </TableCell>
                  <TableCell className="text-[11.5px] capitalize text-muted">{t.status.replace(/_/g, " ")}</TableCell>
                  <TableCell className="whitespace-nowrap text-[11px] text-muted">{relativeTime(t.submittedAt)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <TraceWorkspace trace={demoTrace} suspiciousIds={demoSuspiciousEventIds} />
    </div>
  );
}
