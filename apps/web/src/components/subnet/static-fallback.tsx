"use client";

import { buildEdges, layoutNodes } from "./subnet-layout";
import type { SubnetEdge, SubnetNeuron } from "./subnet-data";
import { cn } from "@/lib/utils";

const W = 640;
const H = 420;

/**
 * Static, accessible fallback for the 3D graph: same deterministic layout
 * projected to 2D, rendered as real focusable buttons. Used for reduced motion
 * and when WebGL is unavailable.
 */
export function StaticSubnetFallback({ neurons, selectedId, onSelect, weightEdges }: { neurons: SubnetNeuron[]; selectedId: string | null; onSelect: (id: string) => void; weightEdges?: SubnetEdge[] }) {
  const positions = layoutNodes(neurons);
  const observerEdges = buildEdges(neurons, positions, weightEdges);
  const project = (p: [number, number, number]): [number, number] => {
    const scale = 46;
    return [W / 2 + p[0] * scale, H / 2 + p[2] * scale * 0.9 - p[1] * 14];
  };

  const edges = observerEdges.flatMap((e) => {
    const from = positions.get(e.from);
    const to = positions.get(e.to);
    return from && to ? [{ from, to, source: e.source }] : [];
  });

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-full w-full" role="group" aria-label="Subnet neurons, static view">
      <g aria-hidden>
        {edges.map((e, i) => {
          const [x1, y1] = project(e.from);
          const [x2, y2] = project(e.to);
          const inferred = e.source === "inferred";
          return (
            <line
              key={i}
              x1={x1}
              y1={y1}
              x2={x2}
              y2={y2}
              stroke={inferred ? "var(--semantic-medium)" : "var(--wc-graph-edge)"}
              strokeOpacity={inferred ? 0.8 : 1}
              strokeWidth={0.8}
              strokeDasharray={inferred ? "4 3" : undefined}
              data-inferred={inferred || undefined}
              data-source={e.source}
            />
          );
        })}
      </g>
      {neurons.map((n) => {
        const p = positions.get(n.id);
        if (!p) return null;
        const [x, y] = project(p);
        const r = n.role === "validator" ? 7 : 4.5;
        const selected = n.id === selectedId;
        return (
          <g
            key={n.id}
            role="button"
            tabIndex={0}
            aria-label={`uid ${n.uid}, ${n.role}, stake ${n.stake.toFixed(2)}, emission ${n.emission.toFixed(4)}`}
            aria-pressed={selected}
            onClick={() => onSelect(n.id)}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onSelect(n.id);
              }
            }}
            className={cn("cursor-pointer outline-none focus-visible:[&>circle]:stroke-signal")}
          >
            <circle
              cx={x}
              cy={y}
              r={r}
              fill={n.role === "validator" ? "var(--accent-intelligence-violet)" : "var(--accent-signal-cyan)"}
              stroke={selected ? "var(--wc-text-primary)" : "transparent"}
              strokeWidth={2}
              opacity={n.active ? 1 : 0.5}
            />
          </g>
        );
      })}
    </svg>
  );
}
