"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";
import { Box, Loader2 } from "lucide-react";
import type { SubnetNode } from "@/lib/api";
import { SUBNET_NODES } from "@/lib/api";
import { useSelectedNode } from "@/stores/subnet";
import { useUiStore } from "@/stores/ui";
import { NodeDetailPanel } from "./node-detail-panel";
import { StaticSubnetFallback } from "./static-fallback";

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

export function SubnetExplorerView({ nodes = SUBNET_NODES }: { nodes?: SubnetNode[] }) {
  const [webgl, setWebgl] = useState<boolean | null>(null);
  const reducedMotion = useUiStore((s) => s.reducedMotion);
  const selectedId = useSelectedNode((s) => s.selectedNodeId);
  const select = useSelectedNode((s) => s.select);

  useEffect(() => {
    setWebgl(detectWebGL());
  }, []);

  const selected = useMemo(() => nodes.find((n) => n.id === selectedId) ?? null, [nodes, selectedId]);

  // Default selection so the detail panel is never empty.
  useEffect(() => {
    if (!selectedId && nodes.length > 0) select(nodes[0]?.id ?? null);
  }, [selectedId, nodes, select]);

  const showCanvas = webgl === true && !reducedMotion;

  return (
    <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_320px]">
      <div className="panel relative overflow-hidden rounded-lg">
        <div className="absolute left-3 top-3 z-10 flex items-center gap-2 text-[10.5px] text-muted">
          <Box className="h-3.5 w-3.5" aria-hidden />
          <span className="rounded-sm border border-hairline bg-obsidian-900/80 px-1.5 py-0.5 font-mono">
            {nodes.length} nodes · {nodes.filter((n) => n.role === "validator").length}V / {nodes.filter((n) => n.role === "miner").length}M
          </span>
          {showCanvas ? (
            <span className="rounded-sm border border-hairline bg-obsidian-900/80 px-1.5 py-0.5">WebGL · drag to orbit · scroll to zoom</span>
          ) : (
            <span className="rounded-sm border border-[color:var(--semantic-medium)]/40 bg-obsidian-900/80 px-1.5 py-0.5 text-[color:var(--semantic-medium)]">
              {webgl === false ? "WebGL unavailable · static view" : "Reduced motion · static view"}
            </span>
          )}
        </div>
        <div className="h-[420px] w-full sm:h-[520px]" role="region" aria-label="Subnet network graph">
          {showCanvas ? (
            <SubnetGraphCanvas nodes={nodes} />
          ) : webgl === null ? (
            <div className="grid h-full place-items-center text-muted">
              <Loader2 className="h-5 w-5 animate-spin" aria-hidden />
            </div>
          ) : (
            <StaticSubnetFallback nodes={nodes} selectedId={selectedId} onSelect={select} />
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
            <span aria-hidden className="h-2 w-2 rounded-full bg-[color:var(--semantic-verified)]" /> Healthy endpoint
          </span>
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="h-2 w-2 rounded-full bg-[color:var(--semantic-medium)]" /> Degraded
          </span>
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="h-2 w-2 rounded-full bg-[color:var(--semantic-critical)]" /> Offline
          </span>
        </div>
      </div>
      <NodeDetailPanel node={selected} onClose={() => select(null)} />
    </div>
  );
}

