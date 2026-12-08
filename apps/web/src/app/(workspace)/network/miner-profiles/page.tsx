import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge, SeverityBadge, StatusDot } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { MINER_EVALUATIONS, MINERS, NETWORK_OVERVIEW, OBSERVATION_WINDOW } from "@/lib/api";
import { shortKey, utcStamp } from "@/lib/utils";
import type { EChartsOption } from "echarts";

export const metadata = { title: "Miner Profiles" };

const COMPONENT_KEYS = ["detection", "evidence", "remediation", "calibration", "false_positive", "latency_reliability"] as const;

export default async function MinerProfilesPage({ searchParams }: { searchParams: Promise<{ miner?: string }> }) {
  const params = await searchParams;
  const selected = MINERS.find((m) => m.id === params.miner) ?? MINERS[0];
  if (!selected) return null;

  const radar: EChartsOption = {
    radar: {
      indicator: COMPONENT_KEYS.map((k) => ({ name: k.replace(/_/g, " "), max: 1 })),
      radius: "62%",
      axisName: { fontSize: 9, color: "#a7b4c8" },
      splitLine: { lineStyle: { color: "rgba(167,180,200,0.12)" } },
      axisLine: { lineStyle: { color: "rgba(167,180,200,0.12)" } },
    },
    tooltip: {},
    series: [
      {
        type: "radar",
        data: [{ value: COMPONENT_KEYS.map((k) => selected.composite[k]), name: selected.displayName, areaStyle: { color: "rgba(55,217,208,0.18)" }, lineStyle: { color: "#37D9D0" }, itemStyle: { color: "#37D9D0" } }],
      },
    ],
  };

  const latencySeries: EChartsOption = {
    grid: { left: 40, right: 12, top: 16, bottom: 24 },
    tooltip: { trigger: "axis" },
    xAxis: { type: "category", data: MINERS.map((m) => m.displayName) },
    yAxis: { type: "value", name: "ms", nameTextStyle: { fontSize: 10 } },
    series: [
      { name: "p50", type: "bar", data: MINERS.map((m) => m.latencyP50Ms), itemStyle: { color: "#37D9D0" }, barMaxWidth: 8 },
      { name: "p95", type: "bar", data: MINERS.map((m) => m.latencyP95Ms), itemStyle: { color: "#F1BD59" }, barMaxWidth: 8 },
    ],
  };

  const evals = MINER_EVALUATIONS.filter((e) => e.miner_hotkey === selected.hotkey);

  return (
    <div>
      <PageHeader
        eyebrow="Network"
        title="Miner Profiles"
        description="Per-miner deep dive: identity, score components, latency distribution and evaluation history. Select a miner from the roster."
      />

      <div className="mb-4 flex flex-wrap gap-1.5" role="list" aria-label="Miner roster">
        {MINERS.slice(0, 12).map((m) => (
          <a
            key={m.id}
            href={`/network/miner-profiles?miner=${m.id}`}
            role="listitem"
            aria-current={m.id === selected.id ? "true" : undefined}
            className={`rounded-md border px-2 py-1 text-[11.5px] ${m.id === selected.id ? "border-signal/50 bg-signal/10 text-signal" : "border-hairline text-secondary hover:border-signal/30"}`}
          >
            {m.displayName}
          </a>
        ))}
      </div>

      <div className="grid gap-3 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-3">
          <Card>
            <CardHeader>
              <div>
                <CardTitle>{selected.displayName}</CardTitle>
                <CardDescription className="font-mono">{shortKey(selected.hotkey, 10, 8)}</CardDescription>
              </div>
              <StatusDot status={selected.status} />
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                ["UID", String(selected.uid)],
                ["Composite", selected.compositeScore.toFixed(3)],
                ["Stake", `${selected.stake.toLocaleString()} τ`],
                ["Trust", selected.trust.toFixed(3)],
                ["Incentive", selected.incentive.toFixed(3)],
                ["Consensus", selected.consensus.toFixed(3)],
                ["Registered", utcStamp(selected.registeredAt).slice(0, 10)],
                ["Region", selected.region],
              ].map(([k, v]) => (
                <div key={k as string}>
                  <p className="text-[10px] uppercase tracking-wider text-muted">{k}</p>
                  <p className="font-display text-[14px] tabular">{v}</p>
                </div>
              ))}
            </CardContent>
            <div className="border-t border-hairline px-4 py-2">
              <SourceLabel source={{ label: `miners/${selected.uid} (simulated)`, mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: NETWORK_OVERVIEW.updatedAt }} />
            </div>
          </Card>

          <Card>
            <CardHeader>
              <div>
                <CardTitle>Evaluation history</CardTitle>
                <CardDescription>Responses to validator challenges for this miner.</CardDescription>
              </div>
            </CardHeader>
            <CardContent className="p-0">
              <Table className="rounded-none border-0">
                <TableHeader>
                  <TableRow>
                    <TableHead>Evaluation</TableHead>
                    <TableHead>Challenge</TableHead>
                    <TableHead>Composite</TableHead>
                    <TableHead>Benchmark</TableHead>
                    <TableHead>Evaluated</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {evals.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={5} className="py-6 text-center text-muted">
                        No evaluations recorded for this miner.
                      </TableCell>
                    </TableRow>
                  )}
                  {evals.map((e) => (
                    <TableRow key={e.evaluation_id}>
                      <TableCell className="font-mono text-[11px]">{e.evaluation_id}</TableCell>
                      <TableCell className="font-mono text-[11px] text-muted">{e.challenge_id}</TableCell>
                      <TableCell className="tabular">{e.composite.toFixed(3)}</TableCell>
                      <TableCell className="text-[11.5px]">{e.benchmark_version}</TableCell>
                      <TableCell className="whitespace-nowrap text-[11px] text-muted">{utcStamp(e.evaluated_at)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div>
                <CardTitle>Latency distribution · all miners</CardTitle>
                <CardDescription>p50 vs p95 response latency.</CardDescription>
              </div>
            </CardHeader>
            <CardContent>
              <Chart option={latencySeries} height={200} summary="Grouped bar chart comparing p50 and p95 latency for all miners." />
            </CardContent>
          </Card>
        </div>

        <aside className="space-y-3" aria-label="Score breakdown">
          <Card>
            <CardHeader>
              <CardTitle>Score components</CardTitle>
            </CardHeader>
            <CardContent>
              <Chart option={radar} height={260} summary={`Radar chart of the six score components for ${selected.displayName}.`} />
              <dl className="mt-2 space-y-1">
                {COMPONENT_KEYS.map((k) => (
                  <div key={k} className="flex items-center justify-between text-[11.5px]">
                    <dt className="capitalize text-muted">{k.replace(/_/g, " ")}</dt>
                    <dd className="tabular">{selected.composite[k].toFixed(3)}</dd>
                  </div>
                ))}
              </dl>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Specializations</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-1.5">
              {selected.specializations.map((s) => (
                <Badge key={s} variant="signal">
                  {s}
                </Badge>
              ))}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Endpoint</CardTitle>
            </CardHeader>
            <CardContent className="space-y-1.5 text-[11.5px]">
              <div className="flex items-center justify-between">
                <span className="text-muted">Status</span>
                <StatusDot status={selected.endpointStatus} />
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted">Version</span>
                <span className="font-mono">{selected.version}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted">Latency</span>
                <span className="tabular">{selected.latencyMs} ms</span>
              </div>
            </CardContent>
          </Card>
        </aside>
      </div>
    </div>
  );
}
