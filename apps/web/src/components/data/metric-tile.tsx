import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import type { Metric } from "@/lib/api";
import { formatDelta, formatNumber } from "@/lib/utils";
import { SourceLabel } from "./source-label";
import { Sparkline } from "./sparkline";
import { cn } from "@/lib/utils";

/**
 * Metric tile. Every tile renders its value, a trend, and a SourceLabel so no
 * number appears without provenance and an observation period.
 */
export function MetricTile({ metric, className }: { metric: Metric; className?: string }) {
  const good = metric.direction === "down" ? (metric.delta ?? 0) <= 0 : (metric.delta ?? 0) >= 0;
  const Icon = metric.delta === null ? Minus : (metric.delta ?? 0) >= 0 ? ArrowUpRight : ArrowDownRight;
  return (
    <div className={cn("panel flex flex-col justify-between gap-3 rounded-lg p-3.5", className)}>
      <div className="flex items-start justify-between gap-2">
        <p className="text-[11.5px] font-medium text-secondary">{metric.label}</p>
        <span
          className={cn(
            "inline-flex items-center gap-0.5 rounded-sm px-1 py-0.5 text-[10.5px] font-medium tabular",
            metric.delta === null
              ? "text-muted"
              : good
                ? "bg-[color:var(--semantic-verified)]/10 text-[color:var(--semantic-verified)]"
                : "bg-[color:var(--semantic-critical)]/10 text-[color:var(--semantic-critical)]",
          )}
          aria-label={metric.delta === null ? "No comparison available" : `${formatDelta(metric.delta)} versus previous window`}
        >
          <Icon className="h-2.5 w-2.5" aria-hidden />
          {formatDelta(metric.delta)}
        </span>
      </div>
      <div className="flex items-end justify-between gap-2">
        <p className="font-display text-[22px] tabular leading-none tracking-tight">{formatNumber(metric.value, metric.format)}</p>
        <Sparkline values={metric.spark} />
      </div>
      <p className="text-[11px] text-muted">{metric.hint}</p>
      <SourceLabel source={metric.source} />
    </div>
  );
}
