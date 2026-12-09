"use client";

import { useRef } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import type { Group } from "three";

/**
 * Decorative brand scene for the landing and auth pages: a faceted
 * observation core with three particle orbits (signal cyan / intelligence
 * violet). This is a brand visual, NOT subnet data - it renders no miner or
 * validator identities. The data-backed visualization lives in
 * components/subnet/subnet-graph-3d.
 */

const CYAN = "#37D9D0";
const VIOLET = "#8A75FF";

function SpinningGroup({
  speed,
  reducedMotion,
  children,
}: {
  speed: number;
  reducedMotion: boolean;
  children: React.ReactNode;
}) {
  const group = useRef<Group>(null);
  useFrame((_, delta) => {
    if (!reducedMotion && group.current) group.current.rotation.y += speed * delta;
  });
  return <group ref={group}>{children}</group>;
}

function OrbitRing({
  radius,
  count,
  color,
  tilt,
  speed,
  reducedMotion,
}: {
  radius: number;
  count: number;
  color: string;
  tilt: [number, number, number];
  speed: number;
  reducedMotion: boolean;
}) {
  const points = useMemoArray(count, radius);
  return (
    <group rotation={tilt}>
      <mesh rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[radius, 0.006, 8, 128]} />
        <meshBasicMaterial color={color} transparent opacity={0.18} />
      </mesh>
      <SpinningGroup speed={speed} reducedMotion={reducedMotion}>
        {points.map((p, i) => (
          <mesh key={i} position={p}>
            <sphereGeometry args={[0.045, 8, 8]} />
            <meshBasicMaterial color={color} transparent opacity={0.85} />
          </mesh>
        ))}
      </SpinningGroup>
    </group>
  );
}

/** Evenly spaced points on a circle of `radius` in the XZ plane. */
function useMemoArray(count: number, radius: number): [number, number, number][] {
  const points: [number, number, number][] = [];
  for (let i = 0; i < count; i++) {
    const a = (i / count) * Math.PI * 2;
    points.push([Math.cos(a) * radius, 0, Math.sin(a) * radius]);
  }
  return points;
}

function Core() {
  return (
    <group>
      <mesh>
        <icosahedronGeometry args={[1.15, 1]} />
        <meshBasicMaterial color="#223149" wireframe transparent opacity={0.5} />
      </mesh>
      <mesh>
        <icosahedronGeometry args={[0.72, 0]} />
        <meshStandardMaterial color="#0C1220" emissive={CYAN} emissiveIntensity={0.25} roughness={0.35} metalness={0.4} flatShading />
      </mesh>
      <mesh>
        <sphereGeometry args={[0.16, 16, 16]} />
        <meshBasicMaterial color={CYAN} />
      </mesh>
      <pointLight intensity={2.2} distance={6} color={CYAN} />
    </group>
  );
}

/** Outermost orbit radius; everything must fit inside the visible frame. */
const OUTER_RADIUS = 3.9;
/** Safety margin so tilted rings + particles clear the edge with room. */
const FIT_MARGIN = 1.12;
/** Never shrink the composition below this — presence matters on phones too. */
const MIN_FIT = 0.58;

/**
 * Scale the whole composition so the outermost orbit stays inside the canvas
 * frame on every aspect ratio. Without this the orbit rings are hard-clipped
 * by the canvas edge, which reads as broken borders.
 */
function FittedScene({ children }: { children: React.ReactNode }) {
  const viewport = useThree((s) => s.viewport);
  const visible = Math.min(viewport.width, viewport.height);
  const fit = Math.max(MIN_FIT, Math.min(1, visible / (2 * OUTER_RADIUS * FIT_MARGIN)));
  return <group scale={fit}>{children}</group>;
}

function SignalScene({ reducedMotion }: { reducedMotion: boolean }) {
  return (
    <>
      <color attach="background" args={["#080B12"]} />
      <fog attach="fog" args={["#080B12", 6, 14]} />
      <ambientLight intensity={0.5} />
      <pointLight position={[6, 6, 6]} intensity={0.9} color={VIOLET} />
      <FittedScene>
        <Core />
        <group rotation={[0.42, 0, 0.18]}>
          <OrbitRing radius={2.1} count={14} color={CYAN} tilt={[0, 0, 0]} speed={0.12} reducedMotion={reducedMotion} />
          <OrbitRing radius={3.0} count={20} color={VIOLET} tilt={[0.5, 0.3, 0]} speed={-0.08} reducedMotion={reducedMotion} />
          <OrbitRing radius={OUTER_RADIUS} count={26} color={CYAN} tilt={[-0.35, 0.6, 0]} speed={0.05} reducedMotion={reducedMotion} />
        </group>
      </FittedScene>
    </>
  );
}

export default function SignalSceneCanvas({ reducedMotion = false }: { reducedMotion?: boolean }) {
  return (
    <Canvas
      camera={{ position: [0, 1.6, 6.4], fov: 42 }}
      dpr={[1, 1.75]}
      gl={{ antialias: true, powerPreference: "low-power" }}
      aria-hidden
    >
      <SignalScene reducedMotion={reducedMotion} />
    </Canvas>
  );
}
