"use client";

import { useMemo } from "react";
import { Canvas } from "@react-three/fiber";
import { Html, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { useSelectedNode } from "@/stores/subnet";
import { useUiStore } from "@/stores/ui";
import { useResolvedTheme, type ResolvedTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";
import { buildEdges, layoutNodes } from "./subnet-layout";
import type { SubnetEdge, SubnetNeuron } from "./subnet-data";

const PALETTE = {
  dark: {
    validator: "#8A75FF",
    miner: "#37D9D0",
    active: "#55D6A2",
    inactive: "#FF526B",
    selected: "#ffffff",
    chainEdge: "#2a3a52",
    inferredEdge: "#F1B95B",
    background: "#080B12",
    lightA: "#37D9D0",
    lightB: "#8A75FF",
  },
  light: {
    validator: "#5B3FD1",
    miner: "#0B7E86",
    active: "#047857",
    inactive: "#D1243F",
    selected: "#0B1220",
    chainEdge: "#64748B",
    inferredEdge: "#B45309",
    background: "#F5F7FB",
    lightA: "#0B7E86",
    lightB: "#5B3FD1",
  },
} as const;

function NodeMesh({ node, position, theme }: { node: SubnetNeuron; position: [number, number, number]; theme: ResolvedTheme }) {
  const selectedId = useSelectedNode((s) => s.selectedNodeId);
  const select = useSelectedNode((s) => s.select);
  const selected = selectedId === node.id;
  const size = node.role === "validator" ? 0.28 : 0.16;
  const status = node.active ? "active" : "inactive";
  const palette = PALETTE[theme];
  return (
    <group position={position}>
      <mesh
        onClick={(e) => {
          e.stopPropagation();
          select(node.id);
        }}
        onPointerOver={(e) => {
          e.stopPropagation();
          document.body.style.cursor = "pointer";
        }}
        onPointerOut={() => {
          document.body.style.cursor = "auto";
        }}
        scale={selected ? 1.6 : 1}
      >
        <sphereGeometry args={[size, 16, 16]} />
        <meshStandardMaterial
          color={node.role === "validator" ? palette.validator : palette.miner}
          emissive={selected ? palette.selected : status === "active" ? palette.active : palette.inactive}
          emissiveIntensity={selected ? (theme === "light" ? 0.5 : 0.9) : 0.35}
          roughness={0.4}
          metalness={0.2}
        />
      </mesh>
      {(selected || node.role === "validator") && (
        <Html center distanceFactor={14} style={{ pointerEvents: "none" }}>
          <span className={cn("whitespace-nowrap rounded border border-hairline bg-obsidian-900/85 px-1.5 py-0.5 text-[10px] text-secondary", selected && "border-signal/50 text-[color:var(--wc-text-primary)]")}>
            uid {node.uid}
          </span>
        </Html>
      )}
    </group>
  );
}

function Edges({ edges, positions, theme }: { edges: { from: string; to: string; source: "chain" | "inferred" }[]; positions: Map<string, [number, number, number]>; theme: ResolvedTheme }) {
  const palette = PALETTE[theme];
  const chainGeometry = useMemo(() => {
    const pts: number[] = [];
    for (const e of edges.filter((x) => x.source === "chain")) {
      const a = positions.get(e.from);
      const b = positions.get(e.to);
      if (!a || !b) continue;
      pts.push(...a, ...b);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
    return g;
  }, [edges, positions]);
  const inferredGeometry = useMemo(() => {
    const pts: number[] = [];
    for (const e of edges.filter((x) => x.source === "inferred")) {
      const a = positions.get(e.from);
      const b = positions.get(e.to);
      if (!a || !b) continue;
      pts.push(...a, ...b);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
    return g;
  }, [edges, positions]);
  return (
    <>
      <lineSegments geometry={chainGeometry}>
        <lineBasicMaterial color={palette.chainEdge} transparent opacity={0.55} />
      </lineSegments>
      {/* Inferred edges are amber and dimmer; the DOM legend states this. */}
      <lineSegments geometry={inferredGeometry}>
        <lineBasicMaterial color={palette.inferredEdge} transparent opacity={0.4} />
      </lineSegments>
    </>
  );
}

function Scene({ neurons, weightEdges, theme }: { neurons: SubnetNeuron[]; weightEdges: SubnetEdge[]; theme: ResolvedTheme }) {
  const positions = useMemo(() => layoutNodes(neurons), [neurons]);
  const edges = useMemo(() => buildEdges(neurons, positions, weightEdges), [neurons, positions, weightEdges]);
  const reducedMotion = useUiStore((s) => s.reducedMotion);
  const palette = PALETTE[theme];
  return (
    <>
      <color attach="background" args={[palette.background]} />
      <ambientLight intensity={theme === "light" ? 0.95 : 0.6} />
      <pointLight position={[10, 10, 10]} intensity={1.2} color={palette.lightA} />
      <pointLight position={[-10, -6, -8]} intensity={0.8} color={palette.lightB} />
      <Edges edges={edges} positions={positions} theme={theme} />
      {neurons.map((n) => {
        const p = positions.get(n.id);
        return p ? <NodeMesh key={n.id} node={n} position={p} theme={theme} /> : null;
      })}
      <OrbitControls enablePan enableZoom enableRotate autoRotate={!reducedMotion} autoRotateSpeed={0.35} minDistance={4} maxDistance={20} makeDefault />
    </>
  );
}

export function SubnetGraphCanvas({ neurons, weightEdges }: { neurons: SubnetNeuron[]; weightEdges: SubnetEdge[] }) {
  const theme = useResolvedTheme();
  return (
    <Canvas camera={{ position: [0, 8, 12], fov: 45 }} dpr={[1, 1.75]} gl={{ antialias: true, powerPreference: "high-performance" }} aria-hidden>
      <Scene neurons={neurons} weightEdges={weightEdges} theme={theme} />
    </Canvas>
  );
}
