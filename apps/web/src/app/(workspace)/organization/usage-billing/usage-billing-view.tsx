"use client";

import Link from "next/link";
import { useMemo } from "react";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Chart } from "@/components/charts/chart";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { metricSource } from "@/lib/api-source";
import { useApiStatus, useSubscription, useUsage } from "@/lib/use-api";
import { utcStamp } from "@/lib/utils";
import type { EChartsOption } from "echarts";

/** Metrics with a plan quota, in the order the API meters them. */
const QUOTA_METRICS = ["analyses", "ingestions", "exports"] as const;

const INACTIVE_STATUSES = new Set(["expired", "canceled"]);

export function UsageBillingView() {
  const apiStatus = useApiStatus();
  const usage = useUsage(apiStatus);
  const subscription = useSubscription(apiStatus);
  const rows = usage.data?.items ?? [];
  const live = subscription.data;

  // The chart option is a fresh object each render; without memoizing, the
  // ECharts wrapper re-initializes the chart on every keystroke of unrelated state.
  const usageOption: EChartsOption = useMemo(
    () => ({
      grid: { left: 48, right: 50, top: 28, bottom: 24 },
      tooltip: { trigger: "axis" },
      legend: { top: 0, right: 0 },
      xAxis: { type: "category", data: rows.map((u) => u.day.slice(5)) },
      yAxis: [
        { type: "value", name: "requests", nameTextStyle: { fontSize: 10 } },
        { type: "value", name: "traces", nameTextStyle: { fontSize: 10 }, splitLine: { show: false } },
      ],
      series: [
        { name: "API requests", type: "bar", data: rows.map((u) => u.apiRequests), itemStyle: { color: "#5798FF" }, barMaxWidth: 24 },
        { name: "Traces ingested", type: "line", yAxisIndex: 1, smooth: true, data: rows.map((u) => u.tracesIngested), lineStyle: { color: "#37D9D0" }, itemStyle: { color: "#37D9D0" } },
      ],
    }),
    [rows],
  );

  const summary: [string, string][] | null = live
    ? [
        ["Plan", live.plan],
        ["Status", live.status],
        ["Seats", String(live.seats)],
        [
          live.trialDaysLeft !== null ? "Trial ends" : "Period ends",
          utcStamp(live.trialEndsAt ?? live.periodEnd).slice(0, 10),
        ],
      ]
    : null;

  const probePending = apiStatus === undefined;
  const queryEnabled = apiStatus?.source === "live";
  const showBillingLoading =
    !live && (probePending || (queryEnabled && subscription.isPending));

  const trialEnded = live !== undefined && INACTIVE_STATUSES.has(live.status);
  const trialDaysLeft = live?.trialDaysLeft ?? null;

  return (
    <div>
      <OfflineBanner />
      <div className="mb-3 flex flex-wrap gap-2">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/usage/summary")} />
        <SourceLabel source={metricSource(apiStatus, "/api/v1/billing/subscription")} />
      </div>

      {trialEnded && (
        <div
          className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md border border-severity-high/50 bg-severity-high/5 px-4 py-3 text-[12px]"
          role="alert"
        >
          <span className="font-medium text-severity-high">Your free trial has ended</span>
          <span className="text-muted">
            Analyses, trace ingestion and exports are paused until you upgrade to a paid plan.
            Your data is kept.
          </span>
          <Link
            href="/signup"
            className="ml-auto rounded bg-signal/90 px-3 py-1.5 text-[11.5px] font-medium text-obsidian-950 hover:bg-signal"
          >
            Upgrade
          </Link>
        </div>
      )}

      {!trialEnded && trialDaysLeft !== null && (
        <div
          className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md border border-signal/40 bg-signal/5 px-4 py-2.5 text-[12px]"
          role="status"
        >
          <span className="font-medium text-signal">Free trial</span>
          <span className="text-muted">
            {trialDaysLeft === 0 ? "Ends today" : `${trialDaysLeft} day${trialDaysLeft === 1 ? "" : "s"} left`} ·
            full platform access on the {live?.plan} plan
          </span>
          <Link
            href="/signup"
            className="ml-auto rounded border border-hairline px-2.5 py-1 text-[11.5px] text-secondary hover:bg-obsidian-800"
          >
            Upgrade
          </Link>
        </div>
      )}

      {subscription.isError && (
        <p className="mb-4 text-[12px] text-severity-high" role="alert">
          Could not read the subscription: {(subscription.error as Error).message}
        </p>
      )}

      {live && summary ? (
        <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {summary.map(([k, v]) => (
            <Card key={k}>
              <CardContent className="py-3">
                <p className="text-[10.5px] uppercase tracking-wider text-muted">{k}</p>
                <p className="font-display text-[20px] tabular">{v}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : showBillingLoading ? (
        <div
          className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4"
          aria-busy="true"
          aria-label="Loading subscription"
        >
          {["Plan", "Status", "Seats", "Period"].map((k) => (
            <Card key={k}>
              <CardContent className="py-3">
                <p className="text-[10.5px] uppercase tracking-wider text-muted">{k}</p>
                <p className="font-display text-[20px] tabular text-muted">—</p>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : (
        <Card className="mb-4">
          <CardContent className="py-4 text-[12px] text-muted">
            {subscription.isError
              ? "Subscription details are unavailable."
              : "Subscription and billing details are unavailable until the API connection is restored."}
          </CardContent>
        </Card>
      )}

      {live && (
        <Card className="mb-4">
          <CardHeader>
            <div>
              <CardTitle>Plan limits</CardTitle>
              <CardDescription>
                Metered against this billing period, from the API&rsquo;s entitlements.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-3">
            {QUOTA_METRICS.map((metric) => {
              const limit = live.quotas[metric];
              const used = live.usage[metric] ?? 0;
              const pct = limit === null || limit === undefined || limit === 0 ? 0 : Math.min(100, Math.round((used / limit) * 100));
              return (
                <div key={metric}>
                  <div className="flex items-baseline justify-between text-[11.5px]">
                    <span className="capitalize text-muted">{metric}</span>
                    <span className="tabular">
                      {used.toLocaleString()} / {limit === null || limit === undefined ? "unlimited" : limit.toLocaleString()}
                    </span>
                  </div>
                  <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-obsidian-800" aria-hidden>
                    <div
                      className={pct >= 90 ? "h-full bg-severity-high" : "h-full bg-signal"}
                      style={{ width: `${limit === null || limit === undefined ? 0 : pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </CardContent>
        </Card>
      )}

      <Card className="mb-4">
        <CardHeader>
          <div>
            <CardTitle>Usage</CardTitle>
            <CardDescription>
              {usage.isPending
                ? "Loading usage from the API…"
                : `Metered API requests and traces ingested${usage.data?.isFallback ? " (demo data)" : ""}${live ? `. Current period ends ${utcStamp(live.trialEndsAt ?? live.periodEnd).slice(0, 10)}` : ""}.`}
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <Chart option={usageOption} height={260} summary="Bar and line chart of API requests and traces ingested." />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <CardTitle>Usage records</CardTitle>
            {usage.data?.isFallback ? <Badge variant="outline">demo data</Badge> : null}
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Period end</TableHead>
                <TableHead>API requests</TableHead>
                <TableHead>Traces ingested</TableHead>
                <TableHead>Analysis runs</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((u) => (
                <TableRow key={u.day}>
                  <TableCell className="font-mono text-[11px]">{u.day}</TableCell>
                  <TableCell className="tabular">{u.apiRequests.toLocaleString()}</TableCell>
                  <TableCell className="tabular">{u.tracesIngested.toLocaleString()}</TableCell>
                  <TableCell className="tabular">{u.benchmarkRuns}</TableCell>
                </TableRow>
              ))}
              {rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={4} className="text-[11.5px] text-muted">
                    No usage recorded yet.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
