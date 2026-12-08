import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { MINERS, WEIGHT_HISTORY, NETWORK_OVERVIEW, OBSERVATION_WINDOW } from "@/lib/api";
import type { EChartsOption } from "echarts";

export const metadata = { title: "Weight Analytics" };

const epochs = [...new Set(WEIGHT_HISTORY.map((w) => w.epoch))];
const topMiners = MINERS.slice(0, 8);

const stackOption: EChartsOption = {
  grid: { left: 40, right: 12, top: 28, bottom: 24 },
  tooltip: { trigger: "axis" },
  legend: { top: 0, type: "scroll", textStyle: { fontSize: 9 } },
  xAxis: { type: "category", data: epochs.map((e) => `e${e}`) },
  yAxis: { type: "value", max: 1 },
  series: topMiners.map((m, i) => ({
    name: m.displayName,
    type: "bar" as const,
    stack: "w",
    barMaxWidth: 22,
    data: epochs.map((epoch) => WEIGHT_HISTORY.find((w) => w.epoch === epoch && w.minerUid === m.uid)?.weight ?? 0),
    itemStyle: { color: ["#37D9D0", "#8A75FF", "#5798FF", "#55D6A2", "#F1BD59", "#FF8B62", "#64B7E8", "#A7B4C8"][i] ?? "#37D9D0" },
  })),
};

const epoch = epochs[epochs.length - 1] ?? 0;
const latest = WEIGHT_HISTORY.filter((w) => w.epoch === epoch).sort((a, b) => b.weight - a.weight);
const concentration = latest.length ? latest[0]?.weight ?? 0 : 0;
const entropy = latest.length ? -latest.reduce((a, w) => a + (w.weight > 0 ? w.weight * Math.log(w.weight) : 0), 0) : 0;

export default function WeightAnalyticsPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Network"
        title="Weight Analytics"
        description="How validators distribute weight across miners each epoch. Weight concentration and entropy indicate whether consensus is converging or spread thin."
      />
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        {[
          ["Latest epoch", String(epoch)],
          ["Top weight share", `${(concentration * 100).toFixed(1)}%`],
          ["Weight entropy", entropy.toFixed(3)],
        ].map(([k, v]) => (
          <Card key={k}>
            <CardContent className="py-3">
              <p className="text-[10.5px] uppercase tracking-wider text-muted">{k}</p>
              <p className="font-display text-[20px] tabular">{v}</p>
            </CardContent>
          </Card>
        ))}
      </div>
      <div className="mb-3">
        <SourceLabel source={{ label: "weights/history (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: NETWORK_OVERVIEW.updatedAt }} />
      </div>

      <Card className="mb-4">
        <CardHeader>
          <div>
            <CardTitle>Weight allocation by epoch</CardTitle>
            <CardDescription>Stacked share per miner across the last 7 epochs.</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <Chart option={stackOption} height={300} summary="Stacked bar chart of weight share per miner across seven epochs." />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Epoch {epoch} weights</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <table className="w-full text-[12px]">
            <caption className="sr-only">Weights per miner for the latest epoch</caption>
            <thead>
              <tr className="border-b border-hairline text-[10.5px] uppercase tracking-wider text-muted">
                <th scope="col" className="px-4 py-2 text-left">Miner</th>
                <th scope="col" className="px-4 py-2 text-right">UID</th>
                <th scope="col" className="px-4 py-2 text-right">Weight</th>
                <th scope="col" className="px-4 py-2 text-left">Share</th>
              </tr>
            </thead>
            <tbody>
              {latest.map((w) => {
                const miner = MINERS.find((m) => m.uid === w.minerUid);
                return (
                  <tr key={w.minerUid} className="border-b border-hairline last:border-0">
                    <td className="px-4 py-2">{miner?.displayName ?? `uid ${w.minerUid}`}</td>
                    <td className="px-4 py-2 text-right font-mono">{w.minerUid}</td>
                    <td className="px-4 py-2 text-right tabular">{w.weight.toFixed(4)}</td>
                    <td className="px-4 py-2">
                      <span aria-hidden className="block h-1.5 rounded-full bg-obsidian-700">
                        <span className="block h-full rounded-full bg-signal" style={{ width: `${Math.min(100, w.weight * 100)}%` }} />
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
