"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import { useUiStore } from "@/stores/ui";
import { useResolvedTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";

const SignalSceneCanvas = dynamic(() => import("./signal-scene"), {
  ssr: false,
  loading: () => <StaticOrbitFallback live={false} />,
});

/** Cheap WebGL probe; if it throws or returns null we never mount the canvas. */
function detectWebGL(): boolean {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2") ?? canvas.getContext("webgl"));
  } catch {
    return false;
  }
}

/**
 * Static SVG orbit fallback: same composition as the 3D scene, rendered as
 * concentric rings. Used for reduced motion and when WebGL is unavailable.
 */
export function StaticOrbitFallback({ live = true }: { live?: boolean }) {
  return (
    <svg
      viewBox="0 0 400 400"
      className={cn("h-full w-full", live && "tw-orbit-live")}
      role="img"
      aria-label="TRACEWARDEN brand signal visualization (static)"
    >
      <g transform="translate(200 200)">
        <circle r="26" fill="var(--accent-signal-cyan)" opacity="0.9" />
        <circle r="26" fill="none" stroke="var(--accent-signal-cyan)" strokeWidth="1.2" strokeDasharray="4 6" opacity="0.5" />
        <circle r="52" fill="none" stroke="var(--obsidian-700)" strokeWidth="1" />
        {[0, 60, 120, 180, 240, 300].map((deg) => (
          <circle
            key={deg}
            cx={74 * Math.cos((deg * Math.PI) / 180)}
            cy={74 * Math.sin((deg * Math.PI) / 180)}
            r="4"
            fill="var(--accent-signal-cyan)"
            opacity="0.85"
          />
        ))}
        <circle r="74" fill="none" stroke="var(--accent-signal-cyan)" strokeWidth="1" opacity="0.35" />
        {[15, 90, 165, 240, 315].map((deg) => (
          <circle
            key={deg}
            cx={106 * Math.cos((deg * Math.PI) / 180)}
            cy={106 * Math.sin((deg * Math.PI) / 180)}
            r="4"
            fill="var(--accent-intelligence-violet)"
            opacity="0.85"
          />
        ))}
        <circle r="106" fill="none" stroke="var(--accent-intelligence-violet)" strokeWidth="1" opacity="0.35" />
        {[0, 40, 80, 120, 160, 200, 240, 280, 320].map((deg) => (
          <circle
            key={deg}
            cx={138 * Math.cos((deg * Math.PI) / 180)}
            cy={138 * Math.sin((deg * Math.PI) / 180)}
            r="3"
            fill="var(--accent-signal-cyan)"
            opacity="0.7"
          />
        ))}
        <circle r="138" fill="none" stroke="var(--accent-signal-cyan)" strokeWidth="1" opacity="0.25" />
      </g>
    </svg>
  );
}

/**
 * Client-only brand signal scene. Renders the WebGL orbit when available and
 * motion is allowed; otherwise the static SVG fallback. Never renders during
 * SSR, so the static build has no WebGL dependency.
 */
export function BrandSignal({ className }: { className?: string }) {
  const reducedMotion = useUiStore((s) => s.reducedMotion);
  const theme = useResolvedTheme();
  const [webgl, setWebgl] = useState<boolean | null>(null);

  useEffect(() => {
    setWebgl(detectWebGL());
  }, []);

  const showCanvas = webgl === true && !reducedMotion;

  return (
    <div
      className={cn("relative overflow-hidden tw-signal-fade", className)}
      aria-hidden={showCanvas ? undefined : true}
    >
      {showCanvas ? (
        <SignalSceneCanvas reducedMotion={false} theme={theme} />
      ) : (
        <StaticOrbitFallback live={!reducedMotion} />
      )}
    </div>
  );
}
