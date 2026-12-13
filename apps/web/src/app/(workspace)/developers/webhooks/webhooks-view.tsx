"use client";

import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusDot } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { demoDataAllowed, metricSource } from "@/lib/api-source";
import { useApiStatus, useWebhooks } from "@/lib/use-api";
import { OfflineBanner } from "@/components/data/offline-banner";
import { utcStamp } from "@/lib/utils";
import { OBSERVATION_WINDOW, WEBHOOKS } from "@/lib/api";

export function WebhooksView() {
  const apiStatus = useApiStatus();
  const webhooks = useWebhooks(apiStatus);
  const demo = demoDataAllowed(apiStatus);
  const rows = webhooks.data?.items ?? (demo ? WEBHOOKS : []);
  const baseSource = metricSource(apiStatus, "/api/v1/webhooks");
  const source = webhooks.data?.isFallback
    ? { ...baseSource, label: webhooks.data.detail, mode: "simulated" as const }
    : baseSource;
  return (
    <div>
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={source} />
      </div>
      {webhooks.data?.isFallback && (
        <p className="mb-3 text-[11px] text-[color:var(--semantic-medium)]" role="status">{webhooks.data.detail}</p>
      )}
      {webhooks.isError && (
        <p className="mb-3 text-[11px] text-[color:var(--semantic-critical)]" role="alert">
          Webhooks could not be loaded: {webhooks.error instanceof Error ? webhooks.error.message : "request failed"}
        </p>
      )}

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
                  <TableCell className="tabular" title={w.successRate === null ? "Delivery totals are not provided by the API" : undefined}>
                    {w.successRate === null ? "—" : `${(w.successRate * 100).toFixed(1)}%`}
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{w.lastDelivery ? utcStamp(w.lastDelivery) : "—"}</TableCell>
                </TableRow>
              ))}
              {rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={5} className="py-8 text-center text-muted" role="status">
                    {webhooks.isLoading
                      ? "Loading webhook endpoints…"
                      : apiStatus?.source === "live"
                        ? "No webhook endpoints are configured."
                        : "Webhook data is unavailable for this session."}
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {demo && (
        <Card>
          <CardHeader>
            <CardTitle>Event types</CardTitle>
            <p className="text-[11px] text-muted">Illustrative event names; the API does not expose a subscription catalog.</p>
          </CardHeader>
          <CardContent className="grid gap-1.5 text-[11.5px] sm:grid-cols-2 lg:grid-cols-3">
            {["finding.created", "finding.verified", "incident.opened", "incident.resolved", "evaluation.completed", "benchmark.completed", "weights.set", "miner.registered", "miner.deregistered", "plan.approved", "plan.executed", "credential.revoked"].map((e) => (
              <span key={e} className="rounded-md border border-hairline px-2 py-1 font-mono text-[10.5px] text-secondary">
                {e}
              </span>
            ))}
            <div className="sm:col-span-2 lg:col-span-3">
              <SourceLabel source={{ label: "illustrative event list", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
