"use client";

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
import { shortKey } from "@/lib/utils";
import type { EChartsOption } from "echarts";

interface Evaluation {
  id: string;
  miner_id: string | null;
  miner_hotkey: string | null;
  miner_display_name: string | null;
  evidence_score: number;
  detection_score: number | null;
  calibration_score: number | null;
  false_positive_score: number | null;
  latency_reliability: number | null;
  composite: number;
}

interface EvaluationPage {
  items: Evaluation[];
  total: number;
}

interface Aggregate {
  key: string;
  label: string;
  runs: number;
  composite: number;
  evidence: number;
  detection: number | null;
  calibration: number | null;
  falsePositive: number | null;
  latency: number | null;
}

function mean(values: (number | null)[]): number | null {
  const present = values.filter((v): v is number => v !== null);
  if (present.length === 0) return null;
  return present.reduce((a, b) => a + b, 0) / present.length;
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

function aggregate(rows: Evaluation[]): Aggregate[] {
  const groups = new Map<string, Evaluation[]>();
  for (const row of rows) {
    const key = row.miner_id ?? row.miner_hotkey ?? "unattributed";
    const group = groups.get(key) ?? [];
    group.push(row);
    groups.set(key, group);
  }
  return [...groups.entries()]
    .map(([key, group]) => ({
      key,
      label:
        group[0]?.miner_display_name ??
        (group[0]?.miner_hotkey ? shortKey(group[0].miner_hotkey, 6, 4) : key === "unattributed" ? "unattributed" : shortKey(key, 6, 4)),
      runs: group.length,
      composite: mean(group.map((e) => e.composite)) ?? 0,
      evidence: mean(group.map((e) => e.evidence_score)) ?? 0,
      detection: mean(group.map((e) => e.detection_score)),
      calibration: mean(group.map((e) => e.calibration_score)),
      falsePositive: mean(group.map((e) => e.false_positive_score)),
      latency: mean(group.map((e) => e.latency_reliability)),
    }))
    .sort((a, b) => b.composite - a.composite);
}

function score(value: number | null): string {
  return value === null ? "—" : value.toFixed(3);
}

export function PerformanceComparisonsView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const evaluations = useQuery({
    queryKey: ["evaluations", apiStatus?.mode, "comparisons"],
    enabled: live,
    queryFn: () => liveRequest<EvaluationPage>("/v1/evaluations?limit=200"),
  });

  const rows = evaluations.data?.items ?? [];
  const aggregates = aggregate(rows).slice(0, 12);
  const chartRows = aggregates.slice(0, 10);

  const option: EChartsOption = {
    grid: { left: 130, right: 20, top: 8, bottom: 24 },
    tooltip: { trigger: "axis" },
    xAxis: { type: "value", min: 0, max: 1 },
    yAxis: { type: "category", inverse: true, data: chartRows.map((a) => a.label) },
    series: [{ type: "bar", data: chartRows.map((a) => Number(a.composite.toFixed(3))), itemStyle: { color: "#8A75FF" }, barMaxWidth: 10 }],
  };

  return (
    <div>
      <PageHeader
        eyebrow="Research"
        title="Performance Comparisons"
        description="Miner performance aggregated from stored evaluations: average composite and score components per miner."
      />
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/evaluations")} />
      </div>

      {evaluations.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Evaluations could not be loaded: {errorText(evaluations.error)}
        </p>
      )}

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Average composite by miner</CardTitle>
              <CardDescription>Ten miners with the highest average composite.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {chartRows.length > 0 ? (
              <Chart option={option} height={320} summary="Horizontal bar chart of average composite score per miner." />
            ) : (
              <p className="py-12 text-center text-[12px] text-muted">
                {evaluations.isPending ? "Loading evaluations…" : "No evaluations recorded yet."}
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Component profile</CardTitle>
              <CardDescription>Average score components per miner.</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="p-0">
            <Table className="rounded-none border-0">
              <TableHeader>
                <TableRow>
                  <TableHead>Miner</TableHead>
                  <TableHead>Runs</TableHead>
                  <TableHead>Composite</TableHead>
                  <TableHead>Evidence</TableHead>
                  <TableHead>Detection</TableHead>
                  <TableHead>Calib.</TableHead>
                  <TableHead>False pos.</TableHead>
                  <TableHead>Latency</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {aggregates.map((a) => (
                  <TableRow key={a.key}>
                    <TableCell className="text-[11.5px]">{a.label}</TableCell>
                    <TableCell className="tabular">{a.runs}</TableCell>
                    <TableCell className="tabular">{a.composite.toFixed(3)}</TableCell>
                    <TableCell className="tabular">{a.evidence.toFixed(3)}</TableCell>
                    <TableCell className="tabular">{score(a.detection)}</TableCell>
                    <TableCell className="tabular">{score(a.calibration)}</TableCell>
                    <TableCell className="tabular">{score(a.falsePositive)}</TableCell>
                    <TableCell className="tabular">{score(a.latency)}</TableCell>
                  </TableRow>
                ))}
                {!evaluations.isPending && aggregates.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={8} className="py-8 text-center text-[11.5px] text-muted">
                      {live ? "No evaluations have been recorded." : "Waiting for an API session…"}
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
