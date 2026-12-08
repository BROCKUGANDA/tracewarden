import Link from "next/link";
import { Columns3 } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge, StatusDot } from "@/components/ui/badge";
import { MINERS, NETWORK_OVERVIEW, OBSERVATION_WINDOW } from "@/lib/api";
import type { EChartsOption } from "echarts";

export const metadata = { title: "Miner Arena" };

const ranked = [...MINERS].sort((a, b) => b.compositeScore - a.compositeScore);

const scatter: EChartsOption = {
  grid: { left: 48, right: 16, top: 16, bottom: 36 },
  tooltip: { trigger: "item" },
  xAxis: { type: "value", name: "p50 latency (ms)", nameLocation: "middle", nameGap: 24, nameTextStyle: { fontSize: 10 } },
  yAxis: { type: "value", name: "composite", nameTextStyle: { fontSize: 10 }, min: 0.3, max: 1 },
  series: [
    {
      type: "scatter",
      symbolSize: 12,
      data: MINERS.filter((m) => m.status === "active").map((m) => ({ value: [m.latencyP50Ms, m.compositeScore], symbolSize: 6 + m.compositeScore * 16, name: m.displayName })),
      itemStyle: { color: "rgba(55,217,208,0.75)" },
    },
  ],
};

const bars: EChartsOption = {
  grid: { left: 100, right: 16, top: 8, bottom: 24 },
  tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
  xAxis: { type: "value", max: 1 },
  yAxis: { type: "category", inverse: true, data: ranked.slice(0, 10).map((m) => m.displayName) },
  series: [{ type: "bar", data: ranked.slice(0, 10).map((m) => m.compositeScore), itemStyle: { color: "#8A75FF" }, barMaxWidth: 12 }],
};

export default function MinerArenaPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Network"
        title="Miner Arena"
        description="Leaderboard of miners ranked by composite benchmark score. Composite weights come from the versioned scoring config (detection, evidence, remediation, calibration, false-positive, latency-reliability)."
      />
      <div className="mb-4">
        <SourceLabel source={{ label: "miners/leaderboard (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: NETWORK_OVERVIEW.updatedAt }} />
      </div>

      <div className="mb-4 grid gap-3 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Composite score · top 10</CardTitle>
              <CardDescription>Weighted benchmark score.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <Chart option={bars} height={280} summary="Horizontal bar chart of the ten highest composite scores among miners." />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Latency vs composite</CardTitle>
              <CardDescription>Active miners only. Bubble size encodes composite.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <Chart option={scatter} height={280} summary="Scatter plot of p50 latency against composite score for active miners." />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Leaderboard · {ranked.length} miners</CardTitle>
          <span className="flex items-center gap-1 text-[11px] text-muted">
            <Columns3 className="h-3.5 w-3.5" aria-hidden /> sortable columns
          </span>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Rank</TableHead>
                <TableHead>Miner</TableHead>
                <TableHead>UID</TableHead>
                <TableHead>Composite</TableHead>
                <TableHead>Detection</TableHead>
                <TableHead>p50 / p95</TableHead>
                <TableHead>Responses</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Specializations</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {ranked.map((m) => (
                <TableRow key={m.id}>
                  <TableCell className="tabular text-muted">#{m.rank}</TableCell>
                  <TableCell>
                    <Link href={`/network/miner-profiles?miner=${m.id}`} className="font-medium hover:text-signal">
                      {m.displayName}
                    </Link>
                    <p className="font-mono text-[10px] text-muted">{m.region}</p>
                  </TableCell>
                  <TableCell className="font-mono text-[11px]">{m.uid}</TableCell>
                  <TableCell className="tabular font-medium">{m.compositeScore.toFixed(3)}</TableCell>
                  <TableCell className="tabular">{m.composite.detection.toFixed(2)}</TableCell>
                  <TableCell className="tabular text-[11.5px]">
                    {m.latencyP50Ms} / {m.latencyP95Ms}
                  </TableCell>
                  <TableCell className="tabular">{m.responses.toLocaleString()}</TableCell>
                  <TableCell>
                    <StatusDot status={m.status} />
                  </TableCell>
                  <TableCell>
                    <span className="flex flex-wrap gap-1">
                      {m.specializations.map((s) => (
                        <Badge key={s} variant="outline">
                          {s}
                        </Badge>
                      ))}
                    </span>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
