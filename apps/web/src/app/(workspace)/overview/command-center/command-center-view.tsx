"use client";

import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { SeverityBadge, StatusDot } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { metricSource, withStale } from "@/lib/api-source";
import {
  useAgents,
  useApiStatus,
  useIncidents,
  useSubscription,
  useTraces,
  useUsage,
} from "@/lib/use-api";
import { relativeTime, utcStamp } from "@/lib/utils";
import { useSessionStore } from "@/stores/session";

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : "request failed";
}

export function CommandCenterView() {
  const apiStatus = useApiStatus();
  const session = useSessionStore((s) => s.session);
  const traces = useTraces(apiStatus);
  const incidents = useIncidents(apiStatus);
  const agents = useAgents(apiStatus);
  const usage = useUsage(apiStatus);
  const subscription = useSubscription(apiStatus);

  const incidentRows = incidents.data?.items ?? [];
  const openIncidents = incidentRows.filter((i) => i.status !== "resolved");
  const traceRows = traces.data?.items ?? [];
  const agentRows = agents.data?.items ?? [];
  const usageRow = usage.data?.items[0];
  const plan = subscription.data;

  const stats = [
    { label: "Open incidents", value: openIncidents.length, href: "/investigate/incidents" },
    { label: "Traces (latest page)", value: traceRows.length, href: "/investigate/trace-explorer" },
    { label: "Agents registered", value: agentRows.length, href: "/organization/agents" },
    { label: "API requests this period", value: usageRow?.apiRequests ?? 0, href: "/organization/usage-billing" },
  ];

  const errors = [
    traces.isError ? `Traces: ${errorText(traces.error)}` : null,
    incidents.isError ? `Incidents: ${errorText(incidents.error)}` : null,
    agents.isError ? `Agents: ${errorText(agents.error)}` : null,
    usage.isError ? `Usage: ${errorText(usage.error)}` : null,
    subscription.isError ? `Subscription: ${errorText(subscription.error)}` : null,
  ].filter(Boolean) as string[];

  return (
    <div>
      <PageHeader
        eyebrow="Overview"
        title="Command Center"
        description="Live workspace intelligence: incidents, traces, agents and usage from the TRACEWARDEN API."
        actions={
          <Button asChild variant="secondary" size="sm">
            <Link href="/investigate/incidents">
              Incidents <ArrowUpRight className="h-3.5 w-3.5" aria-hidden />
            </Link>
          </Button>
        }
      />
      <OfflineBanner />

      {errors.map((error) => (
        <p key={error} className="mb-2 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          {error}
        </p>
      ))}

      <Card className="mb-6">
        <CardContent className="grid gap-4 py-4 sm:grid-cols-2 lg:grid-cols-4">
          {stats.map((s) => (
            <div key={s.label} className="min-w-0">
              <p className="text-[10.5px] uppercase tracking-wider text-muted">{s.label}</p>
              <p className="mt-0.5 font-display text-[20px] tabular">{s.value.toLocaleString()}</p>
              <Link href={s.href} className="text-[11px] text-signal hover:underline">
                Open view
              </Link>
            </div>
          ))}
        </CardContent>
        <div className="border-t border-hairline px-4 py-2">
          <SourceLabel source={withStale(metricSource(apiStatus, "/api/v1"), traces.dataUpdatedAt)} />
        </div>
      </Card>

      <div className="mb-6 grid gap-3 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Workspace</CardTitle>
              <CardDescription>
                {session?.user.organization ?? "Organization"} · role {session?.role ?? "viewer"}
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-1 text-[12px]">
            {plan ? (
              <>
                {[
                  ["Plan", plan.plan],
                  ["Status", plan.status],
                  ["Seats", String(plan.seats)],
                  ["Trial", plan.trialDaysLeft === null ? "none" : `${plan.trialDaysLeft} day(s) left`],
                  ["Period ends", utcStamp(plan.periodEnd).slice(0, 10)],
                ].map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-3 border-b border-hairline py-1 last:border-0">
                    <span className="text-muted">{k}</span>
                    <span className="font-mono">{v}</span>
                  </div>
                ))}
              </>
            ) : (
              <p className="text-muted">
                {subscription.isPending ? "Loading subscription…" : "Subscription unavailable."}
              </p>
            )}
            <SourceLabel source={withStale(metricSource(apiStatus, "/api/v1/billing/subscription"), subscription.dataUpdatedAt)} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Usage this period</CardTitle>
              <CardDescription>Metered requests, trace ingestion and analysis runs.</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-2 text-[12px]">
            {usageRow ? (
              <>
                {[
                  ["API requests", usageRow.apiRequests],
                  ["Traces ingested", usageRow.tracesIngested],
                  ["Benchmark runs", usageRow.benchmarkRuns],
                ].map(([label, value]) => (
                  <div key={String(label)} className="flex items-center justify-between gap-3">
                    <span className="text-muted">{label}</span>
                    <span className="font-mono tabular">{Number(value).toLocaleString()}</span>
                  </div>
                ))}
              </>
            ) : (
              <p className="text-muted">{usage.isPending ? "Loading usage…" : "Usage unavailable."}</p>
            )}
            <SourceLabel source={withStale(metricSource(apiStatus, "/api/v1/usage/summary"), usage.dataUpdatedAt)} />
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-3 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Active incidents</CardTitle>
              <CardDescription>Opened incidents from the API, newest first.</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm">
              <Link href="/investigate/incidents">All incidents</Link>
            </Button>
          </CardHeader>
          <CardContent className="p-0">
            <Table className="rounded-none border-0">
              <TableHeader>
                <TableRow>
                  <TableHead>Incident</TableHead>
                  <TableHead>Severity</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Opened</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {openIncidents.slice(0, 6).map((incident) => (
                  <TableRow key={incident.id}>
                    <TableCell className="max-w-[260px] truncate text-[11.5px]" title={incident.title}>
                      <span className="font-mono text-[10.5px] text-muted">{incident.id}</span> {incident.title}
                    </TableCell>
                    <TableCell>
                      <SeverityBadge severity={incident.severity} />
                    </TableCell>
                    <TableCell>
                      <StatusDot status={incident.status} />
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{relativeTime(incident.openedAt)}</TableCell>
                  </TableRow>
                ))}
                {!incidents.isPending && openIncidents.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={4} className="py-6 text-center text-[11.5px] text-muted">
                      No open incidents.
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Recent traces</CardTitle>
              <CardDescription>Latest trace submissions.</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm">
              <Link href="/investigate/trace-explorer">Trace Explorer</Link>
            </Button>
          </CardHeader>
          <CardContent className="p-0">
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
                {traceRows.slice(0, 6).map((trace) => (
                  <TableRow key={trace.recordId ?? trace.traceId}>
                    <TableCell className="max-w-[220px] truncate font-mono text-[10.5px]">{trace.traceId}</TableCell>
                    <TableCell className="text-[11px] text-muted">{trace.sourceSystem}</TableCell>
                    <TableCell className="tabular">{trace.eventCount}</TableCell>
                    <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{relativeTime(trace.submittedAt)}</TableCell>
                  </TableRow>
                ))}
                {!traces.isPending && traceRows.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={4} className="py-6 text-center text-[11.5px] text-muted">
                      No traces submitted yet.
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
