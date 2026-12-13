import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { PageHeader, SectionTitle } from "@/components/data/page-header";
import { MetricGrid } from "@/components/data/metric-grid";
import { SourceLabel } from "@/components/data/source-label";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { SeverityBadge, StatusDot } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EMISSION_HISTORY, INCIDENTS, NETWORK_OVERVIEW, OPERATIONAL_METRICS, SECURITY_METRICS, ECONOMIC_METRICS, ACTIVITY_FEED } from "@/lib/api";
import { relativeTime } from "@/lib/utils";
import { metricSource } from "@/lib/api-source";
import type { EChartsOption } from "echarts";

const emissionOption: EChartsOption = {
  grid: { left: 40, right: 12, top: 24, bottom: 24 },
  tooltip: { trigger: "axis" },
  legend: { top: 0, right: 0 },
  xAxis: { type: "category", data: EMISSION_HISTORY.map((e) => `e${e.epoch}`) },
  yAxis: { type: "value", name: "α", nameTextStyle: { fontSize: 10 } },
  series: [
    { name: "Miners", type: "bar", stack: "em", data: EMISSION_HISTORY.map((e) => e.minerAlpha), itemStyle: { color: "#37D9D0" }, barMaxWidth: 18 },
    { name: "Validators", type: "bar", stack: "em", data: EMISSION_HISTORY.map((e) => e.validatorAlpha), itemStyle: { color: "#8A75FF" }, barMaxWidth: 18 },
    { name: "Treasury", type: "bar", stack: "em", data: EMISSION_HISTORY.map((e) => e.treasuryAlpha), itemStyle: { color: "#5798FF" }, barMaxWidth: 18 },
  ],
};

const latencyOption: EChartsOption = {
  grid: { left: 40, right: 12, top: 20, bottom: 24 },
  tooltip: { trigger: "axis" },
  xAxis: { type: "category", data: OPERATIONAL_METRICS[0]?.spark.map((_, i) => `${i}h`) ?? [] },
  yAxis: { type: "value", name: "ms", nameTextStyle: { fontSize: 10 } },
  series: [
    { name: "p50", type: "line", smooth: true, showSymbol: false, data: OPERATIONAL_METRICS[0]?.spark ?? [], lineStyle: { color: "#37D9D0" }, areaStyle: { color: "rgba(55,217,208,0.08)" } },
    { name: "p95", type: "line", smooth: true, showSymbol: false, data: OPERATIONAL_METRICS[1]?.spark ?? [], lineStyle: { color: "#F1BD59" } },
  ],
};

export default function CommandCenterPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Overview"
        title="Command Center"
        description="Network, security, operational and economic intelligence for the SAMURAI subnet and enterprise workspace."
        actions={
          <Button asChild variant="secondary" size="sm">
            <Link href="/overview/network-status">
              Network status <ArrowUpRight className="h-3.5 w-3.5" aria-hidden />
            </Link>
          </Button>
        }
      />

      <Card className="mb-6">
        <CardContent className="grid gap-4 py-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { label: "Subnet", value: `netuid ${NETWORK_OVERVIEW.netuid}`, sub: NETWORK_OVERVIEW.name },
            { label: "Phase", value: NETWORK_OVERVIEW.phase, sub: NETWORK_OVERVIEW.mechanism },
            { label: "Epoch · block", value: `${NETWORK_OVERVIEW.epoch} · ${NETWORK_OVERVIEW.blockHeight.toLocaleString()}`, sub: "finalized head" },
            { label: "Registered", value: `${NETWORK_OVERVIEW.registeredValidators}V / ${NETWORK_OVERVIEW.registeredMiners}M`, sub: `${NETWORK_OVERVIEW.activeMiners24h} miners active 24h` },
          ].map((s) => (
            <div key={s.label} className="min-w-0">
              <p className="text-[10.5px] uppercase tracking-wider text-muted">{s.label}</p>
              <p className="mt-0.5 truncate font-display text-[17px] capitalize tabular">{s.value}</p>
              <p className="truncate text-[11px] text-muted">{s.sub}</p>
            </div>
          ))}
        </CardContent>
        <div className="border-t border-hairline px-4 py-2">
          <SourceLabel source={NETWORK_OVERVIEW.source} />
        </div>
      </Card>

      <MetricGrid id="m-security" title="Security intelligence" hint="24h rolling · verification pipeline" metrics={SECURITY_METRICS} />
      <MetricGrid id="m-operational" title="Operational performance" hint="7d rolling · miners & validators" metrics={OPERATIONAL_METRICS} />
      <MetricGrid id="m-economic" title="Economic intelligence" hint="24h · emissions & stake" metrics={ECONOMIC_METRICS} />

      <div className="mb-6 grid gap-3 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Emissions by epoch</CardTitle>
              <CardDescription>Alpha split across miners, validators and treasury. Simulated · subnet/emissions.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <Chart option={emissionOption} summary="Stacked bar chart of alpha emissions per epoch for miners, validators and treasury across 14 epochs." />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Response latency</CardTitle>
              <CardDescription>p50 and p95 miner latency over 24 buckets. Simulated · miners/latency.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <Chart option={latencyOption} summary="Line chart of p50 and p95 miner response latency over 24 time buckets." />
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-3 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Active incidents</CardTitle>
              <CardDescription>Simulated incident fixtures; not workspace incident data.</CardDescription>
            </div>
            <SourceLabel source={metricSource(undefined, "incident fixtures")} />
            <Button asChild variant="ghost" size="sm">
              <Link href="/investigate/incidents">All incidents</Link>
            </Button>
          </CardHeader>
          <CardContent className="p-0">
            <Table className="rounded-none border-0">
              <TableHeader>
                <TableRow>
                  <TableHead>ID</TableHead>
                  <TableHead>Title</TableHead>
                  <TableHead>Severity</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Opened</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {INCIDENTS.slice(0, 5).map((i) => (
                  <TableRow key={i.id}>
                    <TableCell className="font-mono text-[11px] text-muted">{i.id}</TableCell>
                    <TableCell className="max-w-[280px] truncate">{i.title}</TableCell>
                    <TableCell>
                      <SeverityBadge severity={i.severity} />
                    </TableCell>
                    <TableCell>
                      <StatusDot status={i.status} />
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-[11px] text-muted">{relativeTime(i.openedAt)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Latest activity</CardTitle>
              <CardDescription>Simulated fixture entries; not a live workspace feed.</CardDescription>
            </div>
            <SourceLabel source={metricSource(undefined, "activity fixtures")} />
          </CardHeader>
          <CardContent className="space-y-3">
            {ACTIVITY_FEED.slice(0, 6).map((a) => (
              <div key={a.id} className="flex items-start gap-2.5 text-[12px]">
                <span aria-hidden className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-signal/70" />
                <div className="min-w-0">
                  <p className="text-[color:var(--wc-text-primary)]">{a.message}</p>
                  <p className="text-[10.5px] text-muted">
                    {a.actor} · {relativeTime(a.at)}
                  </p>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      <section aria-labelledby="cc-sections" className="mt-6">
        <SectionTitle id="cc-sections">Jump into a workspace</SectionTitle>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { href: "/investigate/trace-explorer", title: "Trace Explorer", desc: "Follow a trace event by event." },
            { href: "/network/subnet-explorer", title: "Subnet Explorer", desc: "3D view of validators and miners." },
            { href: "/research/benchmark-foundry", title: "Benchmark Foundry", desc: "Launch and compare benchmark runs." },
            { href: "/remediation/remediation-plans", title: "Remediation Plans", desc: "Track fixes from proposal to done." },
          ].map((c) => (
            <Link key={c.href} href={c.href} className="panel group rounded-lg p-3.5 transition-colors hover:border-signal/40">
              <p className="flex items-center justify-between font-display text-[13px]">
                {c.title}
                <ArrowUpRight className="h-3.5 w-3.5 text-muted transition-colors group-hover:text-signal" aria-hidden />
              </p>
              <p className="mt-1 text-[11.5px] text-muted">{c.desc}</p>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
