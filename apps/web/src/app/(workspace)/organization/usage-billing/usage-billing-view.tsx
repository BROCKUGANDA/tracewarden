"use client";

import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { BILLING_SUMMARY } from "@/lib/api";
import { metricSource } from "@/lib/api-source";
import { useApiStatus, useUsage } from "@/lib/use-api";
import { formatNumber, utcStamp } from "@/lib/utils";
import type { EChartsOption } from "echarts";

export function UsageBillingView() {
  const apiStatus = useApiStatus();
  const usage = useUsage(apiStatus);
  const rows = usage.data?.items ?? [];

  const usageOption: EChartsOption = {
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
  };

  return (
    <div>
      <OfflineBanner />
      <div className="mb-3 flex flex-wrap gap-2">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/usage/summary")} />
        <SourceLabel source={metricSource(undefined, "billing/summary")} />
      </div>

      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[
          ["Plan", BILLING_SUMMARY.plan],
          ["Seats", `${BILLING_SUMMARY.seats} / ${BILLING_SUMMARY.seatLimit}`],
          ["Monthly base", formatNumber(BILLING_SUMMARY.monthlyUsd, "usd")],
          ["Next invoice", formatNumber(BILLING_SUMMARY.nextInvoiceUsd, "usd")],
        ].map(([k, v]) => (
          <Card key={k}>
            <CardContent className="py-3">
              <p className="text-[10.5px] uppercase tracking-wider text-muted">{k}</p>
              <p className="font-display text-[20px] tabular">{v}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card className="mb-4">
        <CardHeader>
          <div>
            <CardTitle>Usage</CardTitle>
            <CardDescription>
              {usage.isPending
                ? "Loading usage from the API…"
                : `Metered API requests and traces ingested${usage.data?.isFallback ? " (demo data)" : ""}. Next invoice ${utcStamp(BILLING_SUMMARY.nextInvoiceDate).slice(0, 10)}.`}
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <Chart option={usageOption} height={260} summary="Bar and line chart of API requests and traces ingested." />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Usage records</CardTitle>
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
