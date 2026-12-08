import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { StatusDot } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ADVERSARIAL_ROUNDS, OBSERVATION_WINDOW } from "@/lib/api";
import type { EChartsOption } from "echarts";

export const metadata = { title: "Adversarial Testing" };

const option: EChartsOption = {
  grid: { left: 40, right: 12, top: 28, bottom: 40 },
  tooltip: { trigger: "axis" },
  legend: { top: 0, right: 0 },
  xAxis: { type: "category", data: ADVERSARIAL_ROUNDS.map((r) => r.campaign), axisLabel: { interval: 0, width: 80, overflow: "truncate", fontSize: 9 } },
  yAxis: { type: "value" },
  series: [
    { name: "held", type: "bar", stack: "r", data: ADVERSARIAL_ROUNDS.map((r) => r.minersHeld), itemStyle: { color: "#55D6A2" }, barMaxWidth: 26 },
    { name: "breached", type: "bar", stack: "r", data: ADVERSARIAL_ROUNDS.map((r) => r.minersBreached), itemStyle: { color: "#FF526B" }, barMaxWidth: 26 },
  ],
};

export default function AdversarialTestingPage() {
  return (
    <div>
      <PageHeader eyebrow="Research" title="Adversarial Testing" description="Red-team campaigns that mutate attack payloads against the miner fleet to find detectors that break under pressure." />
      <div className="mb-3">
        <SourceLabel source={{ label: "adversarial/campaigns (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>

      <Card className="mb-4">
        <CardHeader>
          <div>
            <CardTitle>Miners held vs breached</CardTitle>
            <CardDescription>Per campaign. “Breached” means the attack succeeded against the miner's detector.</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <Chart option={option} height={260} summary="Stacked bar chart per campaign of miners that held versus miners breached." />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Campaigns</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Campaign</TableHead>
                <TableHead>Attack category</TableHead>
                <TableHead>Rounds</TableHead>
                <TableHead>Breached</TableHead>
                <TableHead>Held</TableHead>
                <TableHead>Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {ADVERSARIAL_ROUNDS.map((r) => (
                <TableRow key={r.id}>
                  <TableCell>
                    <p className="font-medium">{r.campaign}</p>
                    <p className="font-mono text-[10px] text-muted">{r.id}</p>
                  </TableCell>
                  <TableCell className="text-[11.5px]">{r.attackCategory.replace(/_/g, " ")}</TableCell>
                  <TableCell className="tabular">{r.rounds}</TableCell>
                  <TableCell className="tabular text-[color:var(--semantic-critical)]">{r.minersBreached}</TableCell>
                  <TableCell className="tabular text-[color:var(--semantic-verified)]">{r.minersHeld}</TableCell>
                  <TableCell>
                    <StatusDot status={r.status} />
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
