import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { MINER_EVALUATIONS, MINERS, OBSERVATION_WINDOW } from "@/lib/api";
import { shortKey, utcStamp } from "@/lib/utils";
import type { EChartsOption } from "echarts";

export const metadata = { title: "Evaluation History" };

const componentKeys = ["detection", "evidence", "remediation", "calibration", "false_positive", "latency_reliability"] as const;

const option: EChartsOption = {
  grid: { left: 44, right: 12, top: 28, bottom: 24 },
  tooltip: { trigger: "axis" },
  legend: { top: 0, right: 0, type: "scroll", textStyle: { fontSize: 9 } },
  xAxis: { type: "category", data: MINER_EVALUATIONS.map((e) => e.evaluation_id.replace("eval_", "")) },
  yAxis: { type: "value", min: 0, max: 1 },
  series: componentKeys.map((k, i) => ({
    name: k,
    type: "line" as const,
    showSymbol: false,
    smooth: true,
    data: MINER_EVALUATIONS.map((e) => e.components[k]),
    lineStyle: { width: 1, color: ["#37D9D0", "#8A75FF", "#5798FF", "#55D6A2", "#F1BD59", "#FF8B62"][i] ?? "#37D9D0" },
  })),
};

export default function EvaluationHistoryPage() {
  return (
    <div>
      <PageHeader eyebrow="Research" title="Evaluation History" description="Every miner evaluation: score components, composite and versioning. Each row is a MinerEvaluation from @tracewarden/shared-types." />
      <div className="mb-3">
        <SourceLabel source={{ label: "evaluations (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>

      <Card className="mb-4">
        <CardHeader>
          <div>
            <CardTitle>Score components over time</CardTitle>
            <CardDescription>The six weighted components for the 12 most recent evaluations.</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <Chart option={option} height={280} summary="Line chart of the six score components across the twelve most recent miner evaluations." />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Evaluations</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Evaluation</TableHead>
                <TableHead>Miner</TableHead>
                <TableHead>Challenge</TableHead>
                <TableHead>Composite</TableHead>
                <TableHead>Benchmark</TableHead>
                <TableHead>Scoring</TableHead>
                <TableHead>Evaluated</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {MINER_EVALUATIONS.map((e) => {
                const miner = MINERS.find((m) => m.hotkey === e.miner_hotkey);
                return (
                  <TableRow key={e.evaluation_id}>
                    <TableCell className="font-mono text-[11px]">{e.evaluation_id}</TableCell>
                    <TableCell className="text-[11.5px]">{miner?.displayName ?? shortKey(e.miner_hotkey, 6, 4)}</TableCell>
                    <TableCell className="font-mono text-[11px] text-muted">{e.challenge_id}</TableCell>
                    <TableCell className="tabular">{e.composite.toFixed(3)}</TableCell>
                    <TableCell className="text-[11.5px]">{e.benchmark_version}</TableCell>
                    <TableCell className="text-[11.5px] text-muted">{e.scoring_version}</TableCell>
                    <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{utcStamp(e.evaluated_at)}</TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
