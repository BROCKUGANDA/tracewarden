"use client";

import { useMemo } from "react";
import { Background, Controls, Handle, Position, ReactFlow, ReactFlowProvider, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { Trace } from "@tracewarden/shared-types";
import { orderedEvents } from "@tracewarden/shared-types";
import { useUiStore } from "@/stores/ui";
import { useResolvedTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";

const NODE_W = 168;
const NODE_H = 46;

interface AgentGraphProps {
  trace: Trace;
  suspiciousIds: readonly string[];
  selectedEventId: string | null;
  onSelect(eventId: string): void;
}

interface AgentNodeData extends Record<string, unknown> {
  label: string;
  actor: string;
  tool: string | null;
  suspicious: boolean;
  inferred: boolean;
  selected: boolean;
}

function AgentNode({ data }: { data: AgentNodeData }) {
  return (
    <div
      className={cn(
        "rounded-md border bg-obsidian-900/90 px-2.5 py-1.5 text-left shadow-sm",
        data.selected ? "border-signal" : data.suspicious ? "border-[color:var(--semantic-critical)]/60" : "border-hairline",
      )}
      style={{ width: NODE_W, height: NODE_H }}
    >
      <Handle type="target" position={Position.Top} className="!bg-obsidian-700 !border-0 !h-1 !w-1" />
      <p className="truncate text-[11px] font-medium leading-tight text-[color:var(--wc-text-primary)]">{data.label}</p>
      <p className="truncate text-[9.5px] leading-tight text-muted">
        {data.actor}
        {data.tool ? ` · ${data.tool}` : ""}
        {data.inferred ? <span className="ml-1 text-[color:var(--semantic-medium)]">~inferred</span> : null}
      </p>
      <Handle type="source" position={Position.Bottom} className="!bg-obsidian-700 !border-0 !h-1 !w-1" />
    </div>
  );
}

const nodeTypes = { agent: AgentNode };

function Inner({ trace, suspiciousIds, selectedEventId, onSelect }: AgentGraphProps) {
  const reducedMotion = useUiStore((s) => s.reducedMotion);
  const theme = useResolvedTheme();
  const light = theme === "light";
  const edgeColor = light ? "#94A3B8" : "#33465f";
  const inferredColor = light ? "#B45309" : "#F1BD59";
  const gridColor = light ? "#CBD5E1" : "#1b2637";
  const susp = useMemo(() => new Set(suspiciousIds), [suspiciousIds]);

  const { nodes, edges } = useMemo(() => {
    const ordered = orderedEvents(trace);
    const columns = new Map<string, number>();
    const rowsPerCol = new Map<number, number>();
    const n: Node<AgentNodeData>[] = [];
    const e: Edge[] = [];
    const eventIds = new Set(trace.events.map((ev) => ev.event_id));

    for (const ev of ordered) {
      const parent = ev.parent_event_id;
      const col = parent && columns.has(parent) ? (columns.get(parent) ?? 0) + 1 : 0;
      columns.set(ev.event_id, col);
      const row = rowsPerCol.get(col) ?? 0;
      rowsPerCol.set(col, row + 1);
      // An event whose parent is not in the trace is an inferred link back to the session root.
      const inferred = parent !== null && !eventIds.has(parent);
      n.push({
        id: ev.event_id,
        type: "agent",
        position: { x: col * (NODE_W + 44), y: row * (NODE_H + 22) },
        data: {
          label: ev.action,
          actor: ev.actor,
          tool: ev.tool,
          suspicious: susp.has(ev.event_id) || ev.execution_result === "denied",
          inferred,
          selected: ev.event_id === selectedEventId,
        },
      });
      if (parent) {
        e.push({
          id: `e-${parent}-${ev.event_id}`,
          source: parent,
          target: ev.event_id,
          animated: false,
          style: { stroke: inferred ? inferredColor : edgeColor, strokeWidth: 1.2, strokeDasharray: inferred ? "4 3" : undefined },
          label: inferred ? "inferred" : undefined,
          labelStyle: { fill: inferredColor, fontSize: 9 },
        });
      }
    }
    return { nodes: n, edges: e };
  }, [trace, susp, selectedEventId, edgeColor, inferredColor]);

  return (
    <div className="h-[440px] w-full overflow-hidden rounded-lg border border-hairline bg-obsidian-950">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        proOptions={{ hideAttribution: true }}
        onNodeClick={(_, node) => onSelect(node.id)}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable
        minZoom={0.2}
        maxZoom={1.6}
        className={cn(reducedMotion && "[&_.react-flow__edge-path]:!transition-none")}
        aria-label="Agent execution graph"
      >
        <Background color={gridColor} gap={20} size={1} />
        <Controls showInteractive={false} className="!bg-obsidian-900 !border-hairline" />
      </ReactFlow>
    </div>
  );
}

export function AgentExecutionGraph(props: AgentGraphProps) {
  return (
    <ReactFlowProvider>
      <Inner {...props} />
    </ReactFlowProvider>
  );
}
