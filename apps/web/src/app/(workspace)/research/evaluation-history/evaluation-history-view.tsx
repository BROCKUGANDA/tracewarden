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
import { shortKey, utcStamp } from "@/lib/utils";
import type { EChartsOption } from "echarts";

interface Evaluation {
  id: string;
  created_at: string;
  miner_response_id: string | null;
  miner_id: string | null;
  benchmark_version_id: string | null;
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

const COMPONENTS = [
  ["evidence", "evidence_score"],
  ["detection", "detection_score"],
  ["calibration", "calibration_score"],
  ["false positive", "false_positive_score"],
  ["latency", "latency_reliability"],
] as const;

const COLORS = ["#37D9D0", "#8A75FF", "#5798FF", "#55D6A2", "#F1BD59"];

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

function minerLabel(evaluation: Evaluation): string {
  if (evaluation.miner_display_name) return evaluation.miner_display_name;
  if (evaluation.miner_hotkey) return shortKey(evaluation.miner_hotkey, 6, 4);
  if (evaluation.miner_id) return shortKey(evaluation.miner_id, 6, 4);
  return "unattributed";
}

function score(value: number | null): string {
  return value === null ? "—" : value.toFixed(3);
}

export function EvaluationHistoryView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const evaluations = useQuery({
    queryKey: ["evaluations", apiStatus?.mode, "history"],
    enabled: live,
    queryFn: () => liveRequest<EvaluationPage>("/v1/evaluations?limit=100"),
  });

  const rows = evaluations.data?.items ?? [];
  const total = evaluations.data?.total ?? 0;
  const chronological = [...rows].reverse().slice(-12);

  const option: EChartsOption = {
    grid: { left: 44, right: 12, top: 28, bottom: 24 },
    tooltip: { trigger: "axis" },
    legend: { top: 0, right: 0, type: "scroll", textStyle: { fontSize: 9 } },
    xAxis: { type: "category", data: chronological.map((e) => e.id.slice(0, 8)) },
    yAxis: { type: "value", min: 0, max: 1 },
    series: COMPONENTS.map(([name, key], index) => ({
      name,
      type: "line" as const,
      showSymbol: false,
      smooth: true,
      data: chronological.map((e) => e[key]),
      lineStyle: { width: 1, color: COLORS[index] ?? "#37D9D0" },
    })),
  };

  return (
    <div>
      <PageHeader
        eyebrow="Research"
        title="Evaluation History"
        description="Miner evaluations stored by the API: score components, composite and the miner they belong to."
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
      {total > rows.length && (
        <p className="mb-3 text-[11px] text-muted">Showing the latest {rows.length} of {total} evaluations.</p>
      )}

      <Card className="mb-4">
        <CardHeader>
          <div>
            <CardTitle>Score components over time</CardTitle>
            <CardDescription>The five weighted components for the 12 most recent evaluations.</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          {chronological.length > 0 ? (
            <Chart option={option} height={280} summary="Line chart of score components across the most recent miner evaluations." />
          ) : (
            <p className="py-12 text-center text-[12px] text-muted">
              {evaluations.isPending ? "Loading evaluations…" : "No evaluations recorded yet."}
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Evaluations · {rows.length}</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Evaluation</TableHead>
                <TableHead>Miner</TableHead>
                <TableHead>Composite</TableHead>
                <TableHead>Evidence</TableHead>
                <TableHead>Detection</TableHead>
                <TableHead>Calibration</TableHead>
                <TableHead>False pos.</TableHead>
                <TableHead>Latency</TableHead>
                <TableHead>Evaluated</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((e) => (
                <TableRow key={e.id}>
                  <TableCell className="font-mono text-[11px]">{e.id.slice(0, 8)}</TableCell>
                  <TableCell className="text-[11.5px]">{minerLabel(e)}</TableCell>
                  <TableCell className="tabular">{e.composite.toFixed(3)}</TableCell>
                  <TableCell className="tabular">{score(e.evidence_score)}</TableCell>
                  <TableCell className="tabular">{score(e.detection_score)}</TableCell>
                  <TableCell className="tabular">{score(e.calibration_score)}</TableCell>
                  <TableCell className="tabular">{score(e.false_positive_score)}</TableCell>
                  <TableCell className="tabular">{score(e.latency_reliability)}</TableCell>
                  <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{utcStamp(e.created_at)}</TableCell>
                </TableRow>
              ))}
              {!evaluations.isPending && rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={9} className="py-8 text-center text-[11.5px] text-muted">
                    {live ? "No evaluations have been recorded in this workspace." : "Waiting for an API session…"}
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
