"use client";

import { layoutNodes } from "./subnet-layout";
import type { SubnetNeuron } from "./subnet-data";
import { cn } from "@/lib/utils";

const W = 640;
const H = 420;

/**
 * Static, accessible fallback for the 3D graph: same deterministic layout
 * projected to 2D, rendered as real focusable buttons. Used for reduced motion
 * and when WebGL is unavailable.
 */
export function StaticSubnetFallback({ neurons, selectedId, onSelect }: { neurons: SubnetNeuron[]; selectedId: string | null; onSelect: (id: string) => void }) {
  const positions = layoutNodes(neurons);
  const project = (p: [number, number, number]): [number, number] => {
    const scale = 46;
    return [W / 2 + p[0] * scale, H / 2 + p[2] * scale * 0.9 - p[1] * 14];
  };

  const validators = neurons.filter((n) => n.role === "validator");
  const edges = neurons
    .filter((n) => n.role === "miner")
    .flatMap((m) => {
      const mp = positions.get(m.id);
      if (!mp) return [];
      return validators
        .map((v) => ({ v, p: positions.get(v.id), d: positions.get(v.id) ? (mp[0] - (positions.get(v.id)?.[0] ?? 0)) ** 2 + (mp[2] - (positions.get(v.id)?.[2] ?? 0)) ** 2 : Infinity }))
        .sort((a, b) => a.d - b.d)
        .slice(0, 2)
        .filter((x) => x.p)
        .map((x) => ({ from: x.p as [number, number, number], to: mp }));
    });

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-full w-full" role="group" aria-label="Subnet neurons, static view">
      <g aria-hidden>
        {edges.map((e, i) => {
          const [x1, y1] = project(e.from);
          const [x2, y2] = project(e.to);
          return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke="rgba(42,58,82,0.8)" strokeWidth={0.8} />;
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
              fill={n.role === "validator" ? "#8A75FF" : "#37D9D0"}
              stroke={selected ? "#ffffff" : "transparent"}
              strokeWidth={2}
              opacity={n.active ? 1 : 0.5}
            />
          </g>
        );
      })}
    </svg>
  );
}
