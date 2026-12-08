import { PageHeader, SectionTitle } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { MetricTile } from "@/components/data/metric-tile";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { StatusDot } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { NETWORK_OVERVIEW, OPERATIONAL_METRICS, VALIDATORS, MINERS } from "@/lib/api";

export const metadata = { title: "Network Status" };

export default function NetworkStatusPage() {
  const services = [
    { name: "API", status: "healthy" as const, detail: "services/api · p99 41 ms" },
    { name: "Validator fleet", status: VALIDATORS.every((v) => v.endpointStatus !== "offline") ? ("healthy" as const) : ("degraded" as const), detail: `${VALIDATORS.length} validators` },
    { name: "Miner endpoints", status: MINERS.some((m) => m.endpointStatus === "offline") ? ("degraded" as const) : ("healthy" as const), detail: `${MINERS.filter((m) => m.endpointStatus !== "offline").length}/${MINERS.length} reachable` },
    { name: "Chain connection", status: "healthy" as const, detail: "finney · finalized" },
    { name: "Benchmark queue", status: "healthy" as const, detail: "36 challenges waiting" },
  ];
  return (
    <div>
      <PageHeader eyebrow="Overview" title="Network Status" description="Subnet identity, service health and operational metrics for the current observation window." />
      <div className="mb-4">
        <SourceLabel source={NETWORK_OVERVIEW.source} />
      </div>

      <Card className="mb-6">
        <CardHeader>
          <div>
            <CardTitle>{NETWORK_OVERVIEW.name}</CardTitle>
            <CardDescription>
              netuid {NETWORK_OVERVIEW.netuid} · phase {NETWORK_OVERVIEW.phase} · mechanism {NETWORK_OVERVIEW.mechanism}
            </CardDescription>
          </div>
          <span className="rounded-sm border border-hairline px-2 py-0.5 font-mono text-[10.5px] text-muted">block {NETWORK_OVERVIEW.blockHeight.toLocaleString()}</span>
        </CardHeader>
        <CardContent className="grid gap-4 py-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Epoch", String(NETWORK_OVERVIEW.epoch)],
            ["Validators", String(NETWORK_OVERVIEW.registeredValidators)],
            ["Miners", String(NETWORK_OVERVIEW.registeredMiners)],
            ["Active miners · 24h", String(NETWORK_OVERVIEW.activeMiners24h)],
            ["Immunity period", `${NETWORK_OVERVIEW.immunityPeriodBlocks} blocks`],
            ["Registration cost", `${NETWORK_OVERVIEW.registrationCostTao} τ`],
            ["Mechanism", NETWORK_OVERVIEW.mechanism],
            ["Updated", NETWORK_OVERVIEW.updatedAt.slice(0, 10)],
          ].map(([k, v]) => (
            <div key={k}>
              <p className="text-[10.5px] uppercase tracking-wider text-muted">{k}</p>
              <p className="font-display text-[15px] capitalize tabular">{v}</p>
            </div>
          ))}
        </CardContent>
      </Card>

      <section aria-labelledby="ns-health" className="mb-6">
        <SectionTitle id="ns-health" hint="live probe · last 5 minutes">
          Service health
        </SectionTitle>
        <Card>
          <CardContent className="divide-y divide-[color:var(--wc-border)] p-0">
            {services.map((s) => (
              <div key={s.name} className="flex items-center justify-between px-4 py-2.5 text-[12.5px]">
                <span className="font-medium">{s.name}</span>
                <span className="text-[11px] text-muted">{s.detail}</span>
                <StatusDot status={s.status} />
              </div>
            ))}
          </CardContent>
        </Card>
      </section>

      <section aria-labelledby="ns-ops">
        <SectionTitle id="ns-ops" hint="7d rolling">
          Operational metrics
        </SectionTitle>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {OPERATIONAL_METRICS.map((m) => (
            <MetricTile key={m.id} metric={m} />
          ))}
        </div>
      </section>

      <Card className="mt-6">
        <CardHeader>
          <CardTitle>Validator availability</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Validator</TableHead>
                <TableHead>Region</TableHead>
                <TableHead>Version</TableHead>
                <TableHead>Latency</TableHead>
                <TableHead>Uptime</TableHead>
                <TableHead>Endpoint</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {VALIDATORS.map((v) => (
                <TableRow key={v.id}>
                  <TableCell className="font-medium">{v.displayName}</TableCell>
                  <TableCell className="font-mono text-[11px] text-muted">{v.region}</TableCell>
                  <TableCell className="font-mono text-[11px]">{v.version}</TableCell>
                  <TableCell className="tabular">{v.latencyMs} ms</TableCell>
                  <TableCell className="tabular">{v.uptimePct}%</TableCell>
                  <TableCell>
                    <StatusDot status={v.endpointStatus} />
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
