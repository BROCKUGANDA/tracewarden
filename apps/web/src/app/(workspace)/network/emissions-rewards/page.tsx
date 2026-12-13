"use client";

import { useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { shortKey } from "@/lib/utils";
import type { EChartsOption } from "echarts";

interface Emission {
  uid: number;
  hotkey: string;
  role: "validator" | "miner";
  stake: number;
  incentive: number;
  emission: number;
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export default function EmissionsRewardsPage() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const emissions = useQuery({
    queryKey: ["subnet-emissions", apiStatus?.mode],
    enabled: live,
    queryFn: () => liveRequest<Emission[]>("/v1/subnet/emissions"),
  });

  const rows = emissions.data ?? [];
  const minerEmission = rows.filter((r) => r.role === "miner").reduce((sum, r) => sum + r.emission, 0);
  const validatorEmission = rows.filter((r) => r.role === "validator").reduce((sum, r) => sum + r.emission, 0);
  const totalStake = rows.reduce((sum, r) => sum + r.stake, 0);
  const top = rows.slice(0, 12);

  const option: EChartsOption = {
    grid: { left: 90, right: 20, top: 8, bottom: 24 },
    tooltip: { trigger: "axis" },
    xAxis: { type: "value", name: "emission", nameTextStyle: { fontSize: 10 } },
    yAxis: { type: "category", inverse: true, data: top.map((r) => `uid ${r.uid}`) },
    series: [
      {
        type: "bar",
        data: top.map((r) => Number(r.emission.toFixed(4))),
        itemStyle: { color: "#8A75FF" },
        barMaxWidth: 10,
      },
    ],
  };

  return (
    <div>
      <PageHeader
        eyebrow="Network"
        title="Emissions & Rewards"
        description="Current per-neuron emission, incentive and stake as reported by the chain. This is a point-in-time read, not a historical series."
      />
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/subnet/emissions")} />
      </div>

      {emissions.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Emissions could not be loaded: {errorText(emissions.error)}
        </p>
      )}

      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[
          ["Miner emission", minerEmission.toFixed(4)],
          ["Validator emission", validatorEmission.toFixed(4)],
          ["Total emission", (minerEmission + validatorEmission).toFixed(4)],
          ["Total stake", `${totalStake.toLocaleString(undefined, { maximumFractionDigits: 2 })} α`],
        ].map(([label, value]) => (
          <Card key={label}>
            <CardContent className="py-3">
              <p className="text-[10.5px] uppercase tracking-wider text-muted">{label}</p>
              <p className="font-display text-[20px] tabular">{value}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Emission by neuron</CardTitle>
              <CardDescription>Top 12 neurons by current emission.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {top.length > 0 ? (
              <Chart option={option} height={320} summary="Horizontal bar chart of emission per neuron." />
            ) : (
              <p className="py-12 text-center text-[12px] text-muted">
                {emissions.isPending ? "Reading emissions from chain…" : "No emission data returned."}
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Role totals</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-[12px]">
            {(["miner", "validator"] as const).map((role) => {
              const group = rows.filter((r) => r.role === role);
              const emission = group.reduce((sum, r) => sum + r.emission, 0);
              const incentive = group.reduce((sum, r) => sum + r.incentive, 0);
              return (
                <div key={role} className="rounded-md border border-hairline px-3 py-2">
                  <div className="flex items-center justify-between">
                    <Badge>{role}</Badge>
                    <span className="tabular">{group.length} neuron{group.length === 1 ? "" : "s"}</span>
                  </div>
                  <div className="mt-1 flex justify-between text-[11px] text-muted">
                    <span>emission {emission.toFixed(4)}</span>
                    <span>incentive {incentive.toFixed(4)}</span>
                  </div>
                </div>
              );
            })}
          </CardContent>
        </Card>
      </div>

      <Card className="mt-3">
        <CardHeader>
          <CardTitle>Neuron emissions</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>UID</TableHead>
                <TableHead>Hotkey</TableHead>
                <TableHead>Role</TableHead>
                <TableHead>Stake</TableHead>
                <TableHead>Incentive</TableHead>
                <TableHead>Emission</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((r) => (
                <TableRow key={r.uid}>
                  <TableCell className="tabular">{r.uid}</TableCell>
                  <TableCell className="font-mono text-[10.5px] text-muted">{shortKey(r.hotkey, 6, 4)}</TableCell>
                  <TableCell>
                    <Badge>{r.role}</Badge>
                  </TableCell>
                  <TableCell className="tabular">{r.stake.toLocaleString(undefined, { maximumFractionDigits: 3 })}</TableCell>
                  <TableCell className="tabular">{r.incentive.toFixed(4)}</TableCell>
                  <TableCell className="tabular">{r.emission.toFixed(4)}</TableCell>
                </TableRow>
              ))}
              {!emissions.isPending && rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={6} className="py-8 text-center text-[11.5px] text-muted">
                    {live ? "The chain returned no neurons for this subnet." : "Waiting for an API session…"}
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
