import { cn } from "@/lib/utils";

interface SparklineProps {
  values: number[];
  className?: string;
  width?: number;
  height?: number;
  stroke?: string;
  fill?: boolean;
  label?: string;
}

/** Lightweight inline SVG sparkline. Decorative unless a label is supplied. */
export function Sparkline({ values, className, width = 120, height = 30, stroke, fill = true, label }: SparklineProps) {
  if (values.length < 2) return null;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const step = width / (values.length - 1);
  const points = values.map((v, i) => [i * step, height - ((v - min) / range) * (height - 4) - 2] as const);
  const line = points.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const area = `${line} L${width},${height} L0,${height} Z`;
  const color = stroke ?? "var(--accent-signal-cyan)";
  const gid = `sg-${values.length}-${Math.round(min * 1000)}-${Math.round(max * 1000)}`;
  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className={cn("h-8 w-full max-w-[140px]", className)}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      preserveAspectRatio="none"
    >
      {fill && (
        <>
          <defs>
            <linearGradient id={gid} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={color} stopOpacity="0.28" />
              <stop offset="100%" stopColor={color} stopOpacity="0" />
            </linearGradient>
          </defs>
          <path d={area} fill={`url(#${gid})`} />
        </>
      )}
      <path d={line} fill="none" stroke={color} strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}
