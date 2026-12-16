import { Info } from "lucide-react";
import type { MetricSource } from "@/lib/api";
import { utcStamp } from "@/lib/utils";
import { cn } from "@/lib/utils";

/** Always-visible provenance for a number: source, mode and observation window. */
export function SourceLabel({ source, className }: { source: MetricSource; className?: string }) {
  const label =
    source.mode === "simulated"
      ? "Simulated"
      : source.mode === "unavailable"
        ? "Unavailable"
        : source.mode === "stale"
          ? "Stale"
          : "Live";
  const tone =
    source.mode === "simulated" || source.mode === "stale"
      ? "border-[color:var(--semantic-medium)]/40 text-[color:var(--semantic-medium)]"
      : source.mode === "unavailable"
        ? "border-[color:var(--semantic-critical)]/40 text-[color:var(--semantic-critical)]"
        : "border-[color:var(--semantic-verified)]/40 text-[color:var(--semantic-verified)]";
  return (
    <span
      className={cn("inline-flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[10.5px] leading-tight text-muted", className)}
      title={`Observed ${source.observedFrom} → ${source.observedTo}`}
    >
      <span
        className={cn(
          "inline-flex items-center gap-1 rounded-sm border px-1 py-px font-medium uppercase tracking-wide",
          tone,
        )}
      >
        <Info className="h-2.5 w-2.5" aria-hidden />
        {label}
      </span>
      <span className="font-mono">{source.label}</span>
      <span aria-hidden>·</span>
      <span className="tabular">
        {utcStamp(source.observedFrom).slice(0, 10)} → {utcStamp(source.observedTo).slice(0, 10)}
      </span>
    </span>
  );
}
