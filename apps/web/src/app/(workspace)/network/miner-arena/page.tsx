"use client";

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { Columns3 } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { shortKey, utcStamp } from "@/lib/utils";
import type { EChartsOption } from "echarts";

interface Neuron {
  uid: number;
  hotkey: string;
  coldkey: string;
  role: "validator" | "miner";
  stake: number;
  incentive: number;
  emission: number;
  rank: number;
  trust: number;
  consensus: number;
  validator_permit: boolean;
  active: boolean;
}

interface NodePage {
  items: Neuron[];
  total: number;
}

interface Evaluation {
  id: string;
  created_at: string;
  miner_hotkey: string | null;
  miner_display_name: string | null;
  evidence_score: number;
  detection_score: number | null;
  composite: number;
}

interface EvaluationPage {
  items: Evaluation[];
  total: number;
}

/** A miner's leaderboard row: chain identity plus the mean of its stored composites. */
interface LeaderboardRow {
  hotkey: string;
  uid: number;
  stake: number;
  incentive: number;
  emission: number;
  rank: number;
  trust: number;
  active: boolean;
  evaluations: number;
  meanComposite: number | null;
  latestEvaluatedAt: string | null;
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

function buildLeaderboard(miners: Neuron[], evaluations: Evaluation[]): LeaderboardRow[] {
  const byHotkey = new Map<string, Evaluation[]>();
  for (const e of evaluations) {
    if (!e.miner_hotkey) continue;
    byHotkey.set(e.miner_hotkey, [...(byHotkey.get(e.miner_hotkey) ?? []), e]);
  }
  const rows: LeaderboardRow[] = miners.map((m) => {
    const history = byHotkey.get(m.hotkey) ?? [];
    const meanComposite =
      history.length === 0 ? null : history.reduce((sum, e) => sum + e.composite, 0) / history.length;
    const latest = history.reduce<string | null>(
      (acc, e) => (acc === null || Date.parse(e.created_at) > Date.parse(acc) ? e.created_at : acc),
      null,
    );
    return {
      hotkey: m.hotkey,
      uid: m.uid,
      stake: m.stake,
      incentive: m.incentive,
      emission: m.emission,
      rank: m.rank,
      trust: m.trust,
      active: m.active,
      evaluations: history.length,
      meanComposite,
      latestEvaluatedAt: latest,
    };
  });
  // Only evaluated miners are ranked; unevaluated miners keep a null score.
  return rows.sort((a, b) => (b.meanComposite ?? -1) - (a.meanComposite ?? -1) || b.stake - a.stake);
}

export default function MinerArenaPage() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const miners = useQuery({
    queryKey: ["subnet-nodes", apiStatus?.mode, "miner-arena"],
    enabled: live,
    queryFn: () => liveRequest<NodePage>("/v1/subnet/nodes?role=miner&limit=512"),
  });
  const evaluations = useQuery({
    queryKey: ["evaluations", apiStatus?.mode, "miner-arena"],
    enabled: live,
    queryFn: () => liveRequest<EvaluationPage>("/v1/evaluations?limit=200"),
  });

  const rows = useMemo(
    () => buildLeaderboard(miners.data?.items ?? [], evaluations.data?.items ?? []),
    [miners.data, evaluations.data],
  );
  const evaluated = rows.filter((r) => r.meanComposite !== null);

  const bars: EChartsOption = {
    grid: { left: 100, right: 16, top: 8, bottom: 24 },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
    xAxis: { type: "value", max: 1 },
    yAxis: { type: "category", inverse: true, data: evaluated.slice(0, 10).map((r) => `uid ${r.uid}`) },
    series: [{ type: "bar", data: evaluated.slice(0, 10).map((r) => Number((r.meanComposite ?? 0).toFixed(4))), itemStyle: { color: "#8A75FF" }, barMaxWidth: 12 }],
  };

  const scatter: EChartsOption = {
    grid: { left: 48, right: 16, top: 16, bottom: 36 },
    tooltip: { trigger: "item" },
    xAxis: { type: "value", name: "incentive", nameLocation: "middle", nameGap: 24, nameTextStyle: { fontSize: 10 } },
    yAxis: { type: "value", name: "mean composite", nameTextStyle: { fontSize: 10 }, min: 0, max: 1 },
    series: [
      {
        type: "scatter",
        symbolSize: 12,
        data: evaluated.filter((r) => r.active).map((r) => ({ value: [r.incentive, r.meanComposite ?? 0], symbolSize: 6 + (r.meanComposite ?? 0) * 16, name: `uid ${r.uid}` })),
        itemStyle: { color: "rgba(55,217,208,0.75)" },
      },
    ],
  };

  return (
    <div>
      <PageHeader
        eyebrow="Network"
        title="Miner Arena"
        description="Leaderboard of miners on this subnet. Rank is the mean composite of each hotkey's stored evaluations; miners without evaluations are listed but not ranked."
      />
      <OfflineBanner />
      <div className="mb-4">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/subnet/nodes?role=miner + /api/v1/evaluations")} />
      </div>

      {(miners.isError || evaluations.isError) && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          {miners.isError ? `Miners could not be loaded: ${errorText(miners.error)}` : `Evaluations could not be loaded: ${errorText(evaluations.error)}`}
        </p>
      )}

      <div className="mb-4 grid gap-3 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Mean composite · top 10</CardTitle>
              <CardDescription>Average of each miner hotkey&apos;s stored evaluation composites.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {evaluated.length > 0 ? (
              <Chart option={bars} height={280} summary="Horizontal bar chart of the ten highest mean composite scores among miners." />
            ) : (
              <p className="py-12 text-center text-[12px] text-muted">
                {miners.isPending || evaluations.isPending ? "Reading miners and evaluations…" : "No evaluations have been recorded for this subnet's miners."}
              </p>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Incentive vs mean composite</CardTitle>
              <CardDescription>Active, evaluated miners only. Bubble size encodes mean composite.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {evaluated.some((r) => r.active) ? (
              <Chart option={scatter} height={280} summary="Scatter plot of chain incentive against mean evaluation composite for active miners." />
            ) : (
              <p className="py-12 text-center text-[12px] text-muted">No active, evaluated miners to plot.</p>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Leaderboard · {rows.length} miners</CardTitle>
          <span className="flex items-center gap-1 text-[11px] text-muted">
            <Columns3 className="h-3.5 w-3.5" aria-hidden /> {evaluated.length} evaluated
          </span>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Rank</TableHead>
                <TableHead>Miner hotkey</TableHead>
                <TableHead>UID</TableHead>
                <TableHead>Mean composite</TableHead>
                <TableHead>Evaluations</TableHead>
                <TableHead>Stake</TableHead>
                <TableHead>Incentive</TableHead>
                <TableHead>Emission</TableHead>
                <TableHead>Latest evaluation</TableHead>
                <TableHead>Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((m) => (
                <TableRow key={m.hotkey}>
                  <TableCell className="tabular text-muted">
                    {m.meanComposite === null ? "unranked" : `#${evaluated.findIndex((r) => r.hotkey === m.hotkey) + 1}`}
                  </TableCell>
                  <TableCell className="font-mono text-[11px]">{shortKey(m.hotkey, 8, 6)}</TableCell>
                  <TableCell className="tabular">{m.uid}</TableCell>
                  <TableCell className="tabular font-medium">{m.meanComposite === null ? "—" : m.meanComposite.toFixed(3)}</TableCell>
                  <TableCell className="tabular">{m.evaluations}</TableCell>
                  <TableCell className="tabular">{m.stake.toLocaleString(undefined, { maximumFractionDigits: 3 })}</TableCell>
                  <TableCell className="tabular">{m.incentive.toFixed(4)}</TableCell>
                  <TableCell className="tabular">{m.emission.toFixed(5)}</TableCell>
                  <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{m.latestEvaluatedAt ? utcStamp(m.latestEvaluatedAt) : "—"}</TableCell>
                  <TableCell>
                    <Badge>{m.active ? "active" : "inactive"}</Badge>
                  </TableCell>
                </TableRow>
              ))}
              {!miners.isPending && rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={10} className="py-8 text-center text-[11.5px] text-muted">
                    {live ? "The chain returned no miners for this subnet." : "Waiting for an API session…"}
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
