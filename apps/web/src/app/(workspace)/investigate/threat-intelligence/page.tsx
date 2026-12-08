import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { SeverityBadge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { THREAT_ADVISORIES, THREAT_STATS, OBSERVATION_WINDOW } from "@/lib/api";
import type { EChartsOption } from "echarts";

export const metadata = { title: "Threat Intelligence" };

const ranked = [...THREAT_STATS].sort((a, b) => b.findings30d - a.findings30d);

const barOption: EChartsOption = {
  grid: { left: 150, right: 20, top: 8, bottom: 24 },
  tooltip: { trigger: "axis" },
  xAxis: { type: "value" },
  yAxis: { type: "category", inverse: true, data: ranked.slice(0, 12).map((c) => c.label) },
  series: [{ type: "bar", data: ranked.slice(0, 12).map((c) => c.findings30d), itemStyle: { color: "#5798FF" }, barMaxWidth: 10 }],
};

export default function ThreatIntelligencePage() {
  return (
    <div>
      <PageHeader
        eyebrow="Investigate"
        title="Threat Intelligence"
        description="Aggregated findings by threat category over 30 days, plus curated advisories. Categories come from @tracewarden/security-taxonomy."
      />
      <div className="mb-3">
        <SourceLabel source={{ label: "threat-intel/categories (simulated)", mode: "simulated", observedFrom: "2026-11-08T00:00:00.000Z", observedTo: OBSERVATION_WINDOW.to }} />
      </div>

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Findings by category · 30d</CardTitle>
              <CardDescription>Top 12 categories by finding volume.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <Chart option={barOption} height={360} summary="Horizontal bar chart of the top twelve threat categories by 30-day finding count." />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Advisories</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {THREAT_ADVISORIES.map((a) => (
              <article key={a.id} className="rounded-md border border-hairline p-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[10.5px] text-muted">{a.id}</span>
                  <SeverityBadge severity={a.severity} />
                </div>
                <h3 className="mt-1 font-display text-[13px]">{a.title}</h3>
                <p className="mt-0.5 text-[11.5px] text-muted">{a.summary}</p>
                <p className="mt-1 font-mono text-[10px] text-muted">
                  {a.category} · {a.reference}
                </p>
              </article>
            ))}
          </CardContent>
        </Card>
      </div>

      <Card className="mt-3">
        <CardHeader>
          <CardTitle>Category detail</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Category</TableHead>
                <TableHead>Default severity</TableHead>
                <TableHead>Findings · 30d</TableHead>
                <TableHead>Δ vs prev</TableHead>
                <TableHead>Top miner</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {ranked.map((c) => (
                <TableRow key={c.id}>
                  <TableCell>
                    <span className="font-medium">{c.label}</span>
                    <span className="ml-2 font-mono text-[10px] text-muted">{c.id}</span>
                  </TableCell>
                  <TableCell>
                    <SeverityBadge severity={c.severity} />
                  </TableCell>
                  <TableCell className="tabular">{c.findings30d}</TableCell>
                  <TableCell className={c.delta >= 0 ? "tabular text-[color:var(--semantic-high)]" : "tabular text-[color:var(--semantic-verified)]"}>
                    {c.delta >= 0 ? "+" : ""}
                    {c.delta}
                  </TableCell>
                  <TableCell className="text-[11.5px]">{c.topMiner}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
