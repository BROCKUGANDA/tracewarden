import { PageHeader } from "@/components/data/page-header";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { StatusDot } from "@/components/ui/badge";
import { BENCHMARK_RUNS, SCENARIOS } from "@/lib/api";
import { utcStamp } from "@/lib/utils";
import { BenchmarkDatasetsView } from "./benchmark-datasets-view";
import type { EChartsOption } from "echarts";

export const metadata = { title: "Benchmark Foundry" };

const completed = BENCHMARK_RUNS.filter((r) => r.status === "completed").reverse();

const passOption: EChartsOption = {
  grid: { left: 40, right: 12, top: 20, bottom: 24 },
  tooltip: { trigger: "axis" },
  legend: { top: 0, right: 0 },
  xAxis: { type: "category", data: completed.map((r) => r.id) },
  yAxis: { type: "value", min: 0, max: 1 },
  series: [
    { name: "mean composite", type: "line", smooth: true, data: completed.map((r) => r.meanComposite), lineStyle: { color: "#37D9D0" }, itemStyle: { color: "#37D9D0" } },
    { name: "pass rate", type: "line", smooth: true, data: completed.map((r) => r.passRate), lineStyle: { color: "#8A75FF" }, itemStyle: { color: "#8A75FF" } },
  ],
};

export default function BenchmarkFoundryPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Research"
        title="Benchmark Foundry"
        description="Launch benchmark runs against scenario sets and compare miner outcomes. A run evaluates every active miner on the same scenarios with the same scoring config."
      />
      <BenchmarkDatasetsView />

      <div className="mb-4 grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Run outcomes</CardTitle>
              <CardDescription>Mean composite and pass rate per completed run.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <Chart option={passOption} height={240} summary="Line chart of mean composite score and pass rate across completed benchmark runs." />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Scenario sets</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-2">
            {[...new Set(SCENARIOS.map((s) => s.category))].slice(0, 8).map((cat) => (
              <div key={cat} className="rounded-md border border-hairline px-2 py-1.5">
                <p className="truncate text-[11.5px] capitalize">{cat.replace(/_/g, " ")}</p>
                <p className="text-[10px] text-muted">{SCENARIOS.filter((s) => s.category === cat).length} scenario(s)</p>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Benchmark runs</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Run</TableHead>
                <TableHead>Version</TableHead>
                <TableHead>Scenario set</TableHead>
                <TableHead>Miners</TableHead>
                <TableHead>Mean composite</TableHead>
                <TableHead>Pass rate</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Started</TableHead>
                <TableHead>Completed</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {BENCHMARK_RUNS.map((r) => (
                <TableRow key={r.id}>
                  <TableCell className="font-mono text-[11px]">{r.id}</TableCell>
                  <TableCell className="text-[11.5px]">{r.benchmarkVersion}</TableCell>
                  <TableCell className="text-[11.5px]">{r.scenarioSet}</TableCell>
                  <TableCell className="tabular">{r.minersEvaluated}</TableCell>
                  <TableCell className="tabular">{r.meanComposite ? r.meanComposite.toFixed(3) : "—"}</TableCell>
                  <TableCell className="tabular">{r.passRate ? `${(r.passRate * 100).toFixed(0)}%` : "—"}</TableCell>
                  <TableCell>
                    <StatusDot status={r.status} />
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{utcStamp(r.startedAt)}</TableCell>
                  <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{r.completedAt ? utcStamp(r.completedAt) : "—"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
