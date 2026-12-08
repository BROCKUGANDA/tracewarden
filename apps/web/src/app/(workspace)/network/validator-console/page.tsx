import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { StatusDot } from "@/components/ui/badge";
import { VALIDATORS, NETWORK_OVERVIEW, OBSERVATION_WINDOW } from "@/lib/api";
import { shortKey, utcStamp } from "@/lib/utils";
import type { EChartsOption } from "echarts";

export const metadata = { title: "Validator Console" };

const stakeOption: EChartsOption = {
  grid: { left: 110, right: 16, top: 8, bottom: 24 },
  tooltip: { trigger: "axis" },
  xAxis: { type: "value", name: "τ", nameTextStyle: { fontSize: 10 } },
  yAxis: { type: "category", inverse: true, data: [...VALIDATORS].sort((a, b) => b.stake - a.stake).map((v) => v.displayName) },
  series: [{ type: "bar", data: [...VALIDATORS].sort((a, b) => b.stake - a.stake).map((v) => v.stake), itemStyle: { color: "#8A75FF" }, barMaxWidth: 10 }],
};

const vtrustOption: EChartsOption = {
  grid: { left: 40, right: 16, top: 16, bottom: 24 },
  tooltip: { trigger: "axis" },
  xAxis: { type: "category", data: VALIDATORS.map((v) => v.displayName) },
  yAxis: { type: "value", min: 0.6, max: 1 },
  series: [
    { name: "vtrust", type: "line", showSymbol: false, smooth: true, data: VALIDATORS.map((v) => v.vtrust), lineStyle: { color: "#37D9D0" } },
    { name: "uptime/100", type: "line", showSymbol: false, smooth: true, data: VALIDATORS.map((v) => v.uptimePct / 100), lineStyle: { color: "#5798FF" } },
  ],
};

export default function ValidatorConsolePage() {
  const totalStake = VALIDATORS.reduce((a, v) => a + v.stake, 0);
  return (
    <div>
      <PageHeader
        eyebrow="Network"
        title="Validator Console"
        description="The validator set: stake, trust, weights and uptime. Validators dispatch challenges and set weights each epoch."
      />
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        {[
          ["Validators", String(VALIDATORS.length)],
          ["Aggregate stake", `${Math.round(totalStake).toLocaleString()} τ`],
          ["Healthy endpoints", `${VALIDATORS.filter((v) => v.endpointStatus === "healthy").length}/${VALIDATORS.length}`],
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
        <SourceLabel source={{ label: "validators/console (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: NETWORK_OVERVIEW.updatedAt }} />
      </div>

      <div className="mb-4 grid gap-3 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Stake distribution</CardTitle>
              <CardDescription>Stake per validator in TAO.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <Chart option={stakeOption} height={340} summary="Horizontal bar chart of stake per validator." />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Trust & uptime</CardTitle>
              <CardDescription>vtrust and uptime (as a fraction) per validator.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <Chart option={vtrustOption} height={340} summary="Line chart of vtrust and uptime for each validator." />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Validator set</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Validator</TableHead>
                <TableHead>Hotkey</TableHead>
                <TableHead>UID</TableHead>
                <TableHead>Stake</TableHead>
                <TableHead>vtrust</TableHead>
                <TableHead>Dividends</TableHead>
                <TableHead>Weights set</TableHead>
                <TableHead>Last block</TableHead>
                <TableHead>Challenges</TableHead>
                <TableHead>Uptime</TableHead>
                <TableHead>Endpoint</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {VALIDATORS.map((v) => (
                <TableRow key={v.id}>
                  <TableCell className="font-medium">{v.displayName}</TableCell>
                  <TableCell className="font-mono text-[10.5px] text-muted">{shortKey(v.hotkey, 6, 4)}</TableCell>
                  <TableCell className="font-mono text-[11px]">{v.uid}</TableCell>
                  <TableCell className="tabular">{v.stake.toLocaleString()}</TableCell>
                  <TableCell className="tabular">{v.vtrust.toFixed(3)}</TableCell>
                  <TableCell className="tabular">{v.dividends.toFixed(4)}</TableCell>
                  <TableCell className="tabular">{v.weightsSet}</TableCell>
                  <TableCell className="tabular">#{v.lastSetWeightsBlock.toLocaleString()}</TableCell>
                  <TableCell className="tabular">{v.servedChallenges.toLocaleString()}</TableCell>
                  <TableCell className="tabular">{v.uptimePct}%</TableCell>
                  <TableCell>
                    <StatusDot status={v.endpointStatus} />
                    <span className="sr-only">Last seen {utcStamp(NETWORK_OVERVIEW.updatedAt)}</span>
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
