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

interface Neuron {
  uid: number;
  hotkey: string;
  stake: number;
  incentive: number;
  emission: number;
  rank: number;
  trust: number;
  consensus: number;
  validator_permit: boolean;
  active: boolean;
}

interface NodePage {
  items: Neuron[];
  total: number;
}

interface WeightRow {
  validator_uid: number;
  weights: { target_uid: number; weight: number }[];
}

interface WeightsResponse {
  rows: WeightRow[];
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export default function ValidatorConsolePage() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const nodes = useQuery({
    queryKey: ["subnet-nodes", apiStatus?.mode, "validator"],
    enabled: live,
    queryFn: () => liveRequest<NodePage>("/v1/subnet/nodes?role=validator&limit=512"),
  });
  const weights = useQuery({
    queryKey: ["subnet-weights", apiStatus?.mode, "validator-console"],
    enabled: live,
    queryFn: () => liveRequest<WeightsResponse>("/v1/subnet/weights"),
  });

  const rows = [...(nodes.data?.items ?? [])].sort((a, b) => b.stake - a.stake);
  const weightCount = new Map<number, number>();
  for (const row of weights.data?.rows ?? []) weightCount.set(row.validator_uid, row.weights.length);
  const totalStake = rows.reduce((sum, row) => sum + row.stake, 0);
  const withWeights = rows.filter((row) => (weightCount.get(row.uid) ?? 0) > 0).length;

  const top = rows.slice(0, 20);
  const stakeOption: EChartsOption = {
    grid: { left: 70, right: 16, top: 8, bottom: 24 },
    tooltip: { trigger: "axis" },
    xAxis: { type: "value", name: "α stake", nameTextStyle: { fontSize: 10 } },
    yAxis: { type: "category", inverse: true, data: top.map((v) => `uid ${v.uid}`) },
    series: [{ type: "bar", data: top.map((v) => Number(v.stake.toFixed(3))), itemStyle: { color: "#8A75FF" }, barMaxWidth: 10 }],
  };
  const trustOption: EChartsOption = {
    grid: { left: 40, right: 16, top: 16, bottom: 24 },
    tooltip: { trigger: "axis" },
    xAxis: { type: "category", data: top.map((v) => `uid ${v.uid}`) },
    yAxis: { type: "value", min: 0, max: 1 },
    series: [
      { name: "trust", type: "line", showSymbol: false, smooth: true, data: top.map((v) => v.trust), lineStyle: { color: "#37D9D0" } },
      { name: "consensus", type: "line", showSymbol: false, smooth: true, data: top.map((v) => v.consensus), lineStyle: { color: "#5798FF" } },
    ],
  };

  return (
    <div>
      <PageHeader
        eyebrow="Network"
        title="Validator Console"
        description="The validator set read from chain: stake, trust, consensus and how many weight targets each validator sets."
      />
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/subnet/nodes?role=validator")} />
      </div>

      {(nodes.isError || weights.isError) && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          {nodes.isError ? `Validators could not be loaded: ${errorText(nodes.error)}` : `Weights could not be loaded: ${errorText(weights.error)}`}
        </p>
      )}

      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        {[
          ["Validators", String(nodes.data?.total ?? rows.length)],
          ["Aggregate stake", `${totalStake.toLocaleString(undefined, { maximumFractionDigits: 2 })} α`],
          ["With weights set", `${withWeights}/${rows.length}`],
        ].map(([label, value]) => (
          <Card key={label}>
            <CardContent className="py-3">
              <p className="text-[10.5px] uppercase tracking-wider text-muted">{label}</p>
              <p className="font-display text-[20px] tabular">{value}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="mb-4 grid gap-3 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Stake distribution</CardTitle>
              <CardDescription>Top 20 validators by stake.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {top.length > 0 ? (
              <Chart option={stakeOption} height={340} summary="Horizontal bar chart of stake per validator." />
            ) : (
              <p className="py-12 text-center text-[12px] text-muted">
                {nodes.isPending ? "Reading validators from chain…" : "No validators returned."}
              </p>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Trust & consensus</CardTitle>
              <CardDescription>Per validator, same order as the stake chart.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {top.length > 0 ? (
              <Chart option={trustOption} height={340} summary="Line chart of trust and consensus per validator." />
            ) : (
              <p className="py-12 text-center text-[12px] text-muted">No validator data.</p>
            )}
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
                <TableHead>UID</TableHead>
                <TableHead>Hotkey</TableHead>
                <TableHead>Stake</TableHead>
                <TableHead>Trust</TableHead>
                <TableHead>Consensus</TableHead>
                <TableHead>Incentive</TableHead>
                <TableHead>Emission</TableHead>
                <TableHead>Weight targets</TableHead>
                <TableHead>Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((v) => (
                <TableRow key={v.uid}>
                  <TableCell className="tabular">{v.uid}</TableCell>
                  <TableCell className="font-mono text-[10.5px] text-muted">{shortKey(v.hotkey, 6, 4)}</TableCell>
                  <TableCell className="tabular">{v.stake.toLocaleString(undefined, { maximumFractionDigits: 3 })}</TableCell>
                  <TableCell className="tabular">{v.trust.toFixed(3)}</TableCell>
                  <TableCell className="tabular">{v.consensus.toFixed(3)}</TableCell>
                  <TableCell className="tabular">{v.incentive.toFixed(3)}</TableCell>
                  <TableCell className="tabular">{v.emission.toFixed(4)}</TableCell>
                  <TableCell className="tabular">{weightCount.get(v.uid) ?? 0}</TableCell>
                  <TableCell>
                    <Badge>{v.active ? "active" : "inactive"}</Badge>
                  </TableCell>
                </TableRow>
              ))}
              {!nodes.isPending && rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={9} className="py-8 text-center text-[11.5px] text-muted">
                    {live ? "The chain returned no validators for this subnet." : "Waiting for an API session…"}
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
