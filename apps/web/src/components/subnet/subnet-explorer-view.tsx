"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Box, Loader2 } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource, withStale } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { shortKey, utcStamp } from "@/lib/utils";
import { useSelectedNode } from "@/stores/subnet";
import { useUiStore } from "@/stores/ui";
import { NodeDetailPanel } from "./node-detail-panel";
import { StaticSubnetFallback } from "./static-fallback";
import {
  buildWeightEdges,
  toSubnetNeuron,
  type NeuronPage,
  type SubnetOverview,
  type WeightsResponse,
} from "./subnet-data";

const SubnetGraphCanvas = dynamic(() => import("./subnet-graph-3d").then((m) => m.SubnetGraphCanvas), {
  ssr: false,
  loading: () => (
    <div className="grid h-full place-items-center text-muted">
      <span className="flex items-center gap-2 text-[12px]">
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> Loading 3D scene…
      </span>
    </div>
  ),
});

/** Cheap WebGL probe; if it throws or returns null we never mount the canvas. */
function detectWebGL(): boolean {
  if (typeof window === "undefined") return false;
  try {
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2") ?? canvas.getContext("webgl"));
  } catch {
    return false;
  }
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export function SubnetExplorerView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const [webgl, setWebgl] = useState<boolean | null>(null);
  const reducedMotion = useUiStore((s) => s.reducedMotion);
  const selectedId = useSelectedNode((s) => s.selectedNodeId);
  const select = useSelectedNode((s) => s.select);

  const overview = useQuery({
    queryKey: ["subnet-overview", apiStatus?.mode],
    enabled: live,
    queryFn: () => liveRequest<SubnetOverview>("/v1/subnet/overview"),
  });
  const nodes = useQuery({
    queryKey: ["subnet-nodes", apiStatus?.mode, "all"],
    enabled: live,
    queryFn: () => liveRequest<NeuronPage>("/v1/subnet/nodes?limit=512"),
  });
  const weights = useQuery({
    queryKey: ["subnet-weights", apiStatus?.mode, "explorer"],
    enabled: live,
    queryFn: () => liveRequest<WeightsResponse>("/v1/subnet/weights"),
  });

  useEffect(() => {
    setWebgl(detectWebGL());
  }, []);

  const neurons = useMemo(() => (nodes.data?.items ?? []).map(toSubnetNeuron), [nodes.data]);
  const weightEdges = useMemo(() => buildWeightEdges(neurons, weights.data), [neurons, weights.data]);

  const selected = useMemo(() => neurons.find((n) => n.id === selectedId) ?? null, [neurons, selectedId]);

  useEffect(() => {
    // Keep the selection valid as the neuron set changes (first load, refresh,
    // or a selection left over from a previous snapshot).
    if (neurons.length === 0) return;
    if (!selectedId || !neurons.some((n) => n.id === selectedId)) {
      select(neurons[0]?.id ?? null);
    }
  }, [selectedId, neurons, select]);

  const showCanvas = webgl === true && !reducedMotion;
  const validatorCount = neurons.filter((n) => n.role === "validator").length;
  const minerCount = neurons.filter((n) => n.role === "miner").length;
  const source = withStale(metricSource(apiStatus, "/api/v1/subnet/nodes"), nodes.dataUpdatedAt);
  const anyError = overview.isError || nodes.isError || weights.isError;

  return (
    <div className="space-y-3">
      {anyError && (
        <p className="text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          {overview.isError
            ? `Subnet overview could not be loaded: ${errorText(overview.error)}`
            : nodes.isError
              ? `Neurons could not be loaded: ${errorText(nodes.error)}`
              : `Weights could not be loaded: ${errorText(weights.error)}`}
        </p>
      )}

      {overview.data && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {[
            ["Netuid", String(overview.data.netuid)],
            ["Validators", String(overview.data.validator_count)],
            ["Miners", `${overview.data.miner_count} (${overview.data.active_miner_count} active)`],
            ["Total stake", `${overview.data.total_stake.toLocaleString(undefined, { maximumFractionDigits: 2 })} α`],
            ["Total emission", overview.data.total_emission.toFixed(4)],
          ].map(([label, value]) => (
            <Card key={label}>
              <CardContent className="py-3">
                <p className="text-[10.5px] uppercase tracking-wider text-muted">{label}</p>
                <p className="font-display text-[18px] tabular">{value}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
      {overview.data && (
        <p className="text-[11px] text-muted">
          {overview.data.network} · block {overview.data.block} · captured {utcStamp(overview.data.captured_at)}
        </p>
      )}

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="panel relative overflow-hidden rounded-lg">
          <div className="absolute left-3 top-3 z-10 flex flex-wrap items-center gap-2 text-[10.5px] text-muted">
            <Box className="h-3.5 w-3.5" aria-hidden />
            <span className="rounded-sm border border-hairline bg-obsidian-900/80 px-1.5 py-0.5 font-mono">
              {neurons.length} neurons · {validatorCount}V / {minerCount}M
            </span>
            {showCanvas ? (
              <span className="rounded-sm border border-hairline bg-obsidian-900/80 px-1.5 py-0.5">WebGL · drag to orbit · scroll to zoom</span>
            ) : (
              <span className="rounded-sm border border-[color:var(--semantic-medium)]/40 bg-obsidian-900/80 px-1.5 py-0.5 text-[color:var(--semantic-medium)]">
                {webgl === false ? "WebGL unavailable · static view" : "Reduced motion · static view"}
              </span>
            )}
          </div>
          <div className="h-[420px] w-full sm:h-[520px]" role="region" aria-label="Subnet neuron graph">
            {neurons.length === 0 ? (
              <div className="grid h-full place-items-center px-4 text-center text-[12px] text-muted" role="status">
                {nodes.isPending ? "Reading the metagraph…" : "The chain returned no neurons for this subnet."}
              </div>
            ) : showCanvas ? (
              <SubnetGraphCanvas neurons={neurons} weightEdges={weightEdges} />
            ) : webgl === null ? (
              <div className="grid h-full place-items-center text-muted">
                <Loader2 className="h-5 w-5 animate-spin" aria-hidden />
              </div>
            ) : (
              <StaticSubnetFallback neurons={neurons} selectedId={selectedId} onSelect={select} weightEdges={weightEdges} />
            )}
          </div>
          <div className="flex flex-wrap items-center gap-4 border-t border-hairline px-3 py-2 text-[10.5px] text-muted">
            <span className="flex items-center gap-1.5">
              <span aria-hidden className="h-2 w-2 rounded-full bg-intelligence" /> Validator
            </span>
            <span className="flex items-center gap-1.5">
              <span aria-hidden className="h-2 w-2 rounded-full bg-signal" /> Miner
            </span>
            <span className="flex items-center gap-1.5">
              <span aria-hidden className="h-2 w-2 rounded-full bg-[color:var(--semantic-verified)]" /> Active
            </span>
            <span className="flex items-center gap-1.5">
              <span aria-hidden className="h-2 w-2 rounded-full bg-[color:var(--semantic-critical)]" /> Inactive
            </span>
            <span className="ml-auto font-mono">{source.label}</span>
          </div>
          <p className="border-t border-hairline px-3 py-1.5 text-[10.5px] text-muted" role="note">
            {weightEdges.length > 0
              ? "Edges are drawn from on-chain validator weights."
              : "Inferred — no on-chain weights recorded; dashed/amber edges link miners to their nearest validators for grouping only."}
          </p>
        </div>
        <NodeDetailPanel
          node={selected}
          onClose={() => select(null)}
          edgeSource={
            !selected
              ? null
              : weightEdges.some((e) => e.from === selected.id || e.to === selected.id)
                ? "chain"
                : weightEdges.length > 0
                  ? "none"
                  : "inferred"
          }
        />
      </div>

      <Card>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>UID</TableHead>
                <TableHead>Role</TableHead>
                <TableHead>Hotkey</TableHead>
                <TableHead>Stake</TableHead>
                <TableHead>Rank</TableHead>
                <TableHead>Trust</TableHead>
                <TableHead>Consensus</TableHead>
                <TableHead>Emission</TableHead>
                <TableHead>Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {neurons.map((n) => (
                <TableRow key={n.id}>
                  <TableCell className="tabular">{n.uid}</TableCell>
                  <TableCell className="text-[11.5px] capitalize">{n.role}</TableCell>
                  <TableCell className="font-mono text-[10.5px] text-muted">{shortKey(n.hotkey, 6, 4)}</TableCell>
                  <TableCell className="tabular">{n.stake.toLocaleString(undefined, { maximumFractionDigits: 3 })}</TableCell>
                  <TableCell className="tabular">{n.rank.toFixed(3)}</TableCell>
                  <TableCell className="tabular">{n.trust.toFixed(3)}</TableCell>
                  <TableCell className="tabular">{n.consensus.toFixed(3)}</TableCell>
                  <TableCell className="tabular">{n.emission.toFixed(5)}</TableCell>
                  <TableCell className="text-[11px]">{n.active ? "active" : "inactive"}</TableCell>
                </TableRow>
              ))}
              {!nodes.isPending && neurons.length === 0 && (
                <TableRow>
                  <TableCell colSpan={9} className="py-8 text-center text-[11.5px] text-muted">
                    The chain returned no neurons for this subnet.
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
