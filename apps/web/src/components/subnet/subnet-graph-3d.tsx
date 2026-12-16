"use client";

import { useMemo } from "react";
import { Canvas } from "@react-three/fiber";
import { Html, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { useSelectedNode } from "@/stores/subnet";
import { useUiStore } from "@/stores/ui";
import { cn } from "@/lib/utils";
import { buildEdges, layoutNodes } from "./subnet-layout";
import type { SubnetEdge, SubnetNeuron } from "./subnet-data";

const ROLE_COLOR = {
  validator: "#8A75FF",
  miner: "#37D9D0",
} as const;

const STATUS_COLOR = {
  active: "#55D6A2",
  inactive: "#FF526B",
} as const;

function NodeMesh({ node, position }: { node: SubnetNeuron; position: [number, number, number] }) {
  const selectedId = useSelectedNode((s) => s.selectedNodeId);
  const select = useSelectedNode((s) => s.select);
  const selected = selectedId === node.id;
  const size = node.role === "validator" ? 0.28 : 0.16;
  const status = node.active ? "active" : "inactive";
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
          color={ROLE_COLOR[node.role]}
          emissive={selected ? "#ffffff" : STATUS_COLOR[status]}
          emissiveIntensity={selected ? 0.9 : 0.35}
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

function Edges({ edges, positions }: { edges: { from: string; to: string; source: "chain" | "inferred" }[]; positions: Map<string, [number, number, number]> }) {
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
        <lineBasicMaterial color="#2a3a52" transparent opacity={0.55} />
      </lineSegments>
      {/* Inferred edges are amber and dimmer; the DOM legend states this. */}
      <lineSegments geometry={inferredGeometry}>
        <lineBasicMaterial color="#F1B95B" transparent opacity={0.4} />
      </lineSegments>
    </>
  );
}

function Scene({ neurons, weightEdges }: { neurons: SubnetNeuron[]; weightEdges: SubnetEdge[] }) {
  const positions = useMemo(() => layoutNodes(neurons), [neurons]);
  const edges = useMemo(() => buildEdges(neurons, positions, weightEdges), [neurons, positions, weightEdges]);
  const reducedMotion = useUiStore((s) => s.reducedMotion);
  return (
    <>
      <color attach="background" args={["#080B12"]} />
      <ambientLight intensity={0.6} />
      <pointLight position={[10, 10, 10]} intensity={1.2} color="#37D9D0" />
      <pointLight position={[-10, -6, -8]} intensity={0.8} color="#8A75FF" />
      <Edges edges={edges} positions={positions} />
      {neurons.map((n) => {
        const p = positions.get(n.id);
        return p ? <NodeMesh key={n.id} node={n} position={p} /> : null;
      })}
      <OrbitControls enablePan enableZoom enableRotate autoRotate={!reducedMotion} autoRotateSpeed={0.35} minDistance={4} maxDistance={20} makeDefault />
    </>
  );
}

export function SubnetGraphCanvas({ neurons, weightEdges }: { neurons: SubnetNeuron[]; weightEdges: SubnetEdge[] }) {
  return (
    <Canvas camera={{ position: [0, 8, 12], fov: 45 }} dpr={[1, 1.75]} gl={{ antialias: true, powerPreference: "high-performance" }} aria-hidden>
      <Scene neurons={neurons} weightEdges={weightEdges} />
    </Canvas>
  );
}
