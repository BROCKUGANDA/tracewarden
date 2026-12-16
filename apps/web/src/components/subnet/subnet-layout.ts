import type { SubnetEdge, SubnetNeuron } from "./subnet-data";

/**
 * Deterministic 3D layout, kept free of Three.js so it can be shared by the
 * lazy 3D canvas and the static fallback without pulling WebGL into the main chunk.
 * Validators sit on an inner ring ordered by stake; miners on an outer ring whose
 * radius encodes their chain rank (higher rank → closer to the core).
 */
export function layoutNodes(neurons: SubnetNeuron[]): Map<string, [number, number, number]> {
  const positions = new Map<string, [number, number, number]>();
  const validators = neurons.filter((n) => n.role === "validator");
  const miners = neurons.filter((n) => n.role === "miner");
  validators.forEach((n, i) => {
    const a = (i / Math.max(1, validators.length)) * Math.PI * 2;
    positions.set(n.id, [Math.cos(a) * 3.2, (i % 3) * 0.5 - 0.5, Math.sin(a) * 3.2]);
  });
  miners.forEach((n, i) => {
    const a = (i / Math.max(1, miners.length)) * Math.PI * 2 + 0.12;
    const rank = Math.min(1, Math.max(0, n.rank));
    const r = 6.4 + (1 - rank) * 2.2;
    positions.set(n.id, [Math.cos(a) * r, ((i % 5) - 2) * 0.45, Math.sin(a) * r]);
  });
  return positions;
}

/**
 * Edges drawn between neurons. When the on-chain weight matrix is available it
 * is the only source (real validator → target links); otherwise miners are
 * linked to their nearest validators purely for visual grouping.
 */
export type SourcedEdge = { from: string; to: string; source: "chain" | "inferred" };

export function buildEdges(
  neurons: SubnetNeuron[],
  positions: Map<string, [number, number, number]>,
  weightEdges?: SubnetEdge[],
): SourcedEdge[] {
  if (weightEdges && weightEdges.length > 0) {
    return weightEdges.map((e) => ({ from: e.from, to: e.to, source: "chain" as const }));
  }
  const validators = neurons.filter((n) => n.role === "validator");
  const edges: SourcedEdge[] = [];
  for (const miner of neurons.filter((n) => n.role === "miner")) {
    const mp = positions.get(miner.id);
    if (!mp) continue;
    const ranked = validators
      .map((v) => {
        const vp = positions.get(v.id);
        if (!vp) return { v, d: Infinity };
        return { v, d: (mp[0] - vp[0]) ** 2 + (mp[1] - vp[1]) ** 2 + (mp[2] - vp[2]) ** 2 };
      })
      .sort((a, b) => a.d - b.d)
      .slice(0, 2);
    for (const { v } of ranked) edges.push({ from: v.id, to: miner.id, source: "inferred" });
  }
  return edges;
}
