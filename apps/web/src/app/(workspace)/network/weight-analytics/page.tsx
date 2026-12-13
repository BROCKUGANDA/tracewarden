"use client";

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { shortKey, utcStamp } from "@/lib/utils";
import type { EChartsOption } from "echarts";

interface WeightEntry {
  target_uid: number;
  target_hotkey: string | null;
  weight: number;
}

interface WeightRow {
  validator_uid: number;
  validator_hotkey: string | null;
  weights: WeightEntry[];
}

interface WeightsResponse {
  netuid: number;
  block: number;
  captured_at: string;
  rows: WeightRow[];
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export default function WeightAnalyticsPage() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const weights = useQuery({
    queryKey: ["subnet-weights", apiStatus?.mode],
    enabled: live,
    queryFn: () => liveRequest<WeightsResponse>("/v1/subnet/weights"),
  });

  const rows = weights.data?.rows ?? [];
  const incoming = useMemo(() => {
    const totals = new Map<number, number>();
    for (const row of rows) {
      for (const entry of row.weights) {
        totals.set(entry.target_uid, (totals.get(entry.target_uid) ?? 0) + entry.weight);
      }
    }
    return [...totals.entries()].sort((a, b) => b[1] - a[1]);
  }, [rows]);

  const top = incoming.slice(0, 12);
  const option: EChartsOption = {
    grid: { left: 90, right: 20, top: 8, bottom: 24 },
    tooltip: { trigger: "axis" },
    xAxis: { type: "value", name: "Σ weight", nameTextStyle: { fontSize: 10 } },
    yAxis: { type: "category", inverse: true, data: top.map(([uid]) => `uid ${uid}`) },
    series: [{ type: "bar", data: top.map(([, total]) => Number(total.toFixed(4))), itemStyle: { color: "#37D9D0" }, barMaxWidth: 10 }],
  };

  return (
    <div>
      <PageHeader
        eyebrow="Network"
        title="Weight Analytics"
        description="The on-chain weight matrix: which validator sets what, and how much incoming weight each neuron receives."
      />
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/subnet/weights")} />
      </div>

      {weights.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Weights could not be loaded: {errorText(weights.error)}
        </p>
      )}

      {weights.data && (
        <p className="mb-3 text-[11px] text-muted">
          netuid {weights.data.netuid} · block {weights.data.block} · captured {utcStamp(weights.data.captured_at)}
        </p>
      )}

      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        {[
          ["Validators with weights", String(rows.length)],
          ["Weighted targets", String(incoming.length)],
          ["Total weight entries", String(rows.reduce((sum, row) => sum + row.weights.length, 0))],
        ].map(([label, value]) => (
          <Card key={label}>
            <CardContent className="py-3">
              <p className="text-[10.5px] uppercase tracking-wider text-muted">{label}</p>
              <p className="font-display text-[20px] tabular">{value}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card className="mb-4">
        <CardHeader>
          <div>
            <CardTitle>Incoming weight by target</CardTitle>
            <CardDescription>Sum of weights set on each neuron across validators.</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          {top.length > 0 ? (
            <Chart option={option} height={320} summary="Horizontal bar chart of incoming weight per neuron." />
          ) : (
            <p className="py-12 text-center text-[12px] text-muted">
              {weights.isPending ? "Reading weights from chain…" : "No weight rows are set on this subnet."}
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Validator weight rows</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Validator UID</TableHead>
                <TableHead>Hotkey</TableHead>
                <TableHead>Targets</TableHead>
                <TableHead>Weight sum</TableHead>
                <TableHead>Top target</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row) => {
                const total = row.weights.reduce((sum, entry) => sum + entry.weight, 0);
                const best = [...row.weights].sort((a, b) => b.weight - a.weight)[0];
                return (
                  <TableRow key={row.validator_uid}>
                    <TableCell className="tabular">{row.validator_uid}</TableCell>
                    <TableCell className="font-mono text-[10.5px] text-muted">
                      {row.validator_hotkey ? shortKey(row.validator_hotkey, 6, 4) : "—"}
                    </TableCell>
                    <TableCell className="tabular">{row.weights.length}</TableCell>
                    <TableCell className="tabular">{total.toFixed(4)}</TableCell>
                    <TableCell className="text-[11px]">
                      {best ? `uid ${best.target_uid} · ${best.weight.toFixed(4)}` : "—"}
                    </TableCell>
                  </TableRow>
                );
              })}
              {!weights.isPending && rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={5} className="py-8 text-center text-[11.5px] text-muted">
                    {live ? "No weight rows are set on this subnet." : "Waiting for an API session…"}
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
