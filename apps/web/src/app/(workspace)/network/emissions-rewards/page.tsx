import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EMISSION_HISTORY, NETWORK_OVERVIEW, OBSERVATION_WINDOW, ECONOMIC_METRICS } from "@/lib/api";
import { MetricTile } from "@/components/data/metric-tile";
import type { EChartsOption } from "echarts";

export const metadata = { title: "Emissions & Rewards" };

const priceOption: EChartsOption = {
  grid: { left: 40, right: 12, top: 16, bottom: 24 },
  tooltip: { trigger: "axis" },
  xAxis: { type: "category", data: EMISSION_HISTORY.map((e) => e.date.slice(5, 10)) },
  yAxis: { type: "value", name: "τ", nameTextStyle: { fontSize: 10 } },
  series: [
    {
      name: "alpha price",
      type: "line",
      smooth: true,
      showSymbol: false,
      data: EMISSION_HISTORY.map((e) => e.alphaPriceTao),
      lineStyle: { color: "#37D9D0" },
      areaStyle: { color: "rgba(55,217,208,0.08)" },
    },
  ],
};

export default function EmissionsRewardsPage() {
  const totals = EMISSION_HISTORY.reduce(
    (acc, e) => ({
      miner: acc.miner + e.minerAlpha,
      validator: acc.validator + e.validatorAlpha,
      treasury: acc.treasury + e.treasuryAlpha,
    }),
    { miner: 0, validator: 0, treasury: 0 },
  );
  return (
    <div>
      <PageHeader
        eyebrow="Network"
        title="Emissions & Rewards"
        description="Alpha emissions split between miners, validators and treasury, with the alpha price series. Reward values here are simulated for the demo subnet; no chain data is invented."
      />
      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {ECONOMIC_METRICS.slice(1, 4).map((m) => (
          <MetricTile key={m.id} metric={m} />
        ))}
      </div>
      <div className="mb-3">
        <SourceLabel source={{ label: "subnet/emissions (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: NETWORK_OVERVIEW.updatedAt }} />
      </div>

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Alpha price</CardTitle>
              <CardDescription>Alpha token price in TAO across 14 epochs.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <Chart option={priceOption} height={240} summary="Line chart of alpha price in TAO across fourteen epochs." />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>14-epoch totals</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-3 gap-3">
            {[
              ["Miners", totals.miner],
              ["Validators", totals.validator],
              ["Treasury", totals.treasury],
            ].map(([k, v]) => (
              <div key={k as string}>
                <p className="text-[10.5px] uppercase tracking-wider text-muted">{k}</p>
                <p className="font-display text-[18px] tabular">{(v as number).toFixed(1)} α</p>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      <Card className="mt-3">
        <CardHeader>
          <CardTitle>Emission history</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Epoch</TableHead>
                <TableHead>Date</TableHead>
                <TableHead>Miners</TableHead>
                <TableHead>Validators</TableHead>
                <TableHead>Treasury</TableHead>
                <TableHead>Alpha price</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {[...EMISSION_HISTORY].reverse().map((e) => (
                <TableRow key={e.epoch}>
                  <TableCell className="font-mono text-[11px]">{e.epoch}</TableCell>
                  <TableCell className="text-[11.5px] text-muted">{e.date.slice(0, 10)}</TableCell>
                  <TableCell className="tabular">{e.minerAlpha.toFixed(2)} α</TableCell>
                  <TableCell className="tabular">{e.validatorAlpha.toFixed(2)} α</TableCell>
                  <TableCell className="tabular">{e.treasuryAlpha.toFixed(2)} α</TableCell>
                  <TableCell className="tabular">{e.alphaPriceTao.toFixed(4)} τ</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
