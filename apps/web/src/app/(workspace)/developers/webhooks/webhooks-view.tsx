"use client";

import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusDot } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { metricSource } from "@/lib/api-source";
import { useApiStatus, useWebhooks } from "@/lib/use-api";
import { OfflineBanner } from "@/components/data/offline-banner";
import { utcStamp } from "@/lib/utils";

export function WebhooksView() {
  const apiStatus = useApiStatus();
  const webhooks = useWebhooks(apiStatus);
  const rows = webhooks.data?.items ?? [];
  return (
    <div>
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/webhooks")} />
      </div>

      <Card className="mb-4">
        <CardHeader>
          <CardTitle>Endpoints</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>URL</TableHead>
                <TableHead>Events</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Success rate</TableHead>
                <TableHead>Last delivery</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((w) => (
                <TableRow key={w.id}>
                  <TableCell className="max-w-[320px] truncate font-mono text-[11px]">{w.url}</TableCell>
                  <TableCell className="text-[11px] text-muted">{w.events.join(", ")}</TableCell>
                  <TableCell>
                    <StatusDot status={w.status === "paused" ? "paused" : w.status === "failing" ? "failing" : "active"} />
                  </TableCell>
                  <TableCell className="tabular">{(w.successRate * 100).toFixed(1)}%</TableCell>
                  <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{utcStamp(w.lastDelivery)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Event types</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-1.5 text-[11.5px] sm:grid-cols-2 lg:grid-cols-3">
          {["finding.created", "finding.verified", "incident.opened", "incident.resolved", "evaluation.completed", "benchmark.completed", "weights.set", "miner.registered", "miner.deregistered", "plan.approved", "plan.executed", "credential.revoked"].map((e) => (
            <span key={e} className="rounded-md border border-hairline px-2 py-1 font-mono text-[10.5px] text-secondary">
              {e}
            </span>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
