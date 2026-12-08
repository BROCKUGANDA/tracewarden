import type { SubnetNode } from "@/lib/api";

/**
 * Deterministic 3D layout, kept free of Three.js so it can be shared by the
 * lazy 3D canvas and the static fallback without pulling WebGL into the main chunk.
 * Validators sit on an inner ring; miners on an outer ring whose radius encodes
 * their composite score (higher score → closer to the core).
 */
export function layoutNodes(nodes: SubnetNode[]): Map<string, [number, number, number]> {
  const positions = new Map<string, [number, number, number]>();
  const validators = nodes.filter((n) => n.role === "validator");
  const miners = nodes.filter((n) => n.role === "miner");
  validators.forEach((n, i) => {
    const a = (i / Math.max(1, validators.length)) * Math.PI * 2;
    positions.set(n.id, [Math.cos(a) * 3.2, (i % 3) * 0.5 - 0.5, Math.sin(a) * 3.2]);
  });
  miners.forEach((n, i) => {
    const a = (i / Math.max(1, miners.length)) * Math.PI * 2 + 0.12;
    const r = 6.4 + (1 - n.score) * 2.2;
    positions.set(n.id, [Math.cos(a) * r, ((i % 5) - 2) * 0.45, Math.sin(a) * r]);
  });
  return positions;
}

/** Validator→miner edges: each miner is linked to its 2 nearest validators. */
export function buildEdges(nodes: SubnetNode[], positions: Map<string, [number, number, number]>): { from: string; to: string }[] {
  const validators = nodes.filter((n) => n.role === "validator");
  const edges: { from: string; to: string }[] = [];
  for (const miner of nodes.filter((n) => n.role === "miner")) {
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
    for (const { v } of ranked) edges.push({ from: v.id, to: miner.id });
  }
  return edges;
}
