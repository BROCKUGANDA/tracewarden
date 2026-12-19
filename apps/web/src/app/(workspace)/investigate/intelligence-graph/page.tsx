"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Background,
  Controls,
  ReactFlow,
  ReactFlowProvider,
  type Edge,
  type Node,
} from "@xyflow/react";
import { PageHeader } from "@/components/data/page-header";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { SourceLabel } from "@/components/data/source-label";
import { liveRequest } from "@/lib/live";
import { metricSource, withStale } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { useResolvedTheme } from "@/lib/theme";

interface GraphNode {
  id: string;
  kind: string;
  label: string;
}

interface GraphEdge {
  source: string;
  target: string;
  kind: string;
  source_kind: string;
  observed_at: string | null;
}

interface GraphResponse {
  kind: string;
  depth: number;
  window_days: number;
  truncated: boolean;
  nodes: GraphNode[];
  edges: GraphEdge[];
}

const KIND_X: Record<string, number> = {
  agent: 0,
  policy: 0,
  trace: 260,
  finding: 520,
  incident: 780,
  evidence: 780,
  evaluation: 520,
  miner: 780,
};

function GraphCanvas({ data, onSelect }: { data: GraphResponse; onSelect: (id: string) => void }) {
  const theme = useResolvedTheme();
  const light = theme === "light";
  const edgeColor = light ? "#94A3B8" : "#33465f";
  const labelColor = light ? "#475569" : "#98A9BA";
  const gridColor = light ? "#CBD5E1" : "#1b2637";
  const { nodes, edges } = useMemo(() => {
    const counters: Record<string, number> = {};
    const nodes: Node[] = data.nodes.map((n) => {
      const x = KIND_X[n.kind] ?? 260;
      const y = (counters[n.kind] = (counters[n.kind] ?? 0) + 40);
      return {
        id: n.id,
        position: { x, y },
        data: { label: `${n.kind}: ${n.label}` },
      };
    });
    const edges: Edge[] = data.edges.map((e, i) => ({
      id: `${e.source}->${e.target}:${e.kind}:${i}`,
      source: e.source,
      target: e.target,
      label: e.kind,
      title: `${e.kind} (recorded${e.observed_at ? ` ${e.observed_at.slice(0, 10)}` : ""})`,
      style: { stroke: edgeColor, strokeWidth: 1.1 },
      labelStyle: { fill: labelColor, fontSize: 9 },
    }));
    return { nodes, edges };
  }, [data, edgeColor, labelColor]);

  return (
    <div className="h-[480px] w-full overflow-hidden rounded-lg border border-hairline bg-obsidian-950">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        proOptions={{ hideAttribution: true }}
        onNodeClick={(_, node) => onSelect(node.id)}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable
        minZoom={0.2}
        maxZoom={1.6}
        aria-label="Cross-investigation intelligence graph. All edges are recorded relationships."
      >
        <Background color={gridColor} gap={20} size={1} />
        <Controls showInteractive={false} className="!bg-obsidian-900 !border-hairline" />
      </ReactFlow>
    </div>
  );
}

const selectCls =
  "rounded-md border border-hairline bg-obsidian-900 px-2 py-1.5 text-[12px] text-foreground";

export default function IntelligenceGraphPage() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const [kind, setKind] = useState("agent");
  const [depth, setDepth] = useState(2);
  const [windowDays, setWindowDays] = useState(30);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const graph = useQuery({
    queryKey: ["intelligence-graph", kind, depth, windowDays],
    enabled: live,
    queryFn: () =>
      liveRequest<GraphResponse>(
        `/v1/graph?kind=${kind}&depth=${depth}&window_days=${windowDays}&limit=200`,
      ),
  });
  const data = graph.data;
  const selected = data?.nodes.find((n) => n.id === selectedId) ?? null;
  const selectedEdges = useMemo(
    () =>
      (data?.edges ?? []).filter((e) => e.source === selectedId || e.target === selectedId),
    [data, selectedId],
  );

  return (
    <div>
      <PageHeader
        eyebrow="Investigate"
        title="Intelligence Graph"
        description="Recorded relationships between agents, traces, findings, evidence, incidents, policies, evaluations, and miners. Every edge traces to a stored record."
      />
      <OfflineBanner />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <label className="text-[11px] text-muted">
          Focal kind{" "}
          <select className={selectCls} value={kind} onChange={(e) => { setKind(e.target.value); setSelectedId(null); }} aria-label="Focal kind">
            <option value="agent">Agents</option>
            <option value="finding">Findings</option>
            <option value="miner">Miners</option>
          </select>
        </label>
        <label className="text-[11px] text-muted">
          Depth{" "}
          <select className={selectCls} value={depth} onChange={(e) => setDepth(Number(e.target.value))} aria-label="Depth">
            <option value={1}>1</option>
            <option value={2}>2</option>
            <option value={3}>3</option>
          </select>
        </label>
        <label className="text-[11px] text-muted">
          Window{" "}
          <select className={selectCls} value={windowDays} onChange={(e) => setWindowDays(Number(e.target.value))} aria-label="Window days">
            <option value={7}>7 days</option>
            <option value={30}>30 days</option>
            <option value={90}>90 days</option>
          </select>
        </label>
        <SourceLabel source={withStale(metricSource(apiStatus, "/api/v1/graph"), graph.dataUpdatedAt)} />
      </div>

      {!live ? (
        <Card><CardContent className="py-8 text-center text-[12px] text-muted">A live API session is required to build the graph.</CardContent></Card>
      ) : graph.isPending ? (
        <Card><CardContent className="py-8 text-center text-[12px] text-muted">Building graph from recorded relationships…</CardContent></Card>
      ) : graph.isError ? (
        <Card><CardContent className="py-8 text-center text-[12px] text-[color:var(--semantic-critical)]" role="alert">Graph is unavailable from the API.</CardContent></Card>
      ) : !data || data.nodes.length === 0 ? (
        <Card><CardContent className="py-8 text-center text-[12px] text-muted">No recorded relationships in this window.</CardContent></Card>
      ) : (
        <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_300px]">
          <div>
            <ReactFlowProvider>
              <GraphCanvas data={data} onSelect={setSelectedId} />
            </ReactFlowProvider>
            {data.truncated && (
              <p className="mt-2 text-[11px] text-[color:var(--semantic-medium)]" role="status">
                Graph truncated at the node limit; narrow the window or depth to see the remainder.
              </p>
            )}
          </div>
          <Card>
            <CardHeader>
              <CardTitle>Node inspection</CardTitle>
              <CardDescription>Source record for every relationship is listed below.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-[11.5px]">
              {!selected ? (
                <p className="text-muted">Select a node to inspect its recorded relationships.</p>
              ) : (
                <>
                  <p>
                    <span className="text-muted">Kind:</span> {selected.kind}
                  </p>
                  <p>
                    <span className="text-muted">Label:</span> {selected.label}
                  </p>
                  <p className="break-all font-mono text-[10.5px]">
                    <span className="text-muted">ID:</span> {selected.id}
                  </p>
                  <p className="font-medium">Relationships ({selectedEdges.length})</p>
                  {selectedEdges.map((e) => (
                    <p key={`${e.source}->${e.target}:${e.kind}`} className="font-mono text-[10.5px] text-muted">
                      {e.kind}: {e.source === selectedId ? e.target : e.source}
                      {e.observed_at ? ` · observed ${e.observed_at.slice(0, 10)}` : ""}
                    </p>
                  ))}
                </>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
