"use client";

import { WifiOff, RefreshCw } from "lucide-react";
import { useApiStatus } from "@/lib/use-api";
import { cn } from "@/lib/utils";

/**
 * Always-visible data-source indicator. Shows an offline banner when the API
 * is unreachable or unauthenticated, so no page can silently present demo
 * data as live.
 */
export function OfflineBanner({ className }: { className?: string }) {
  const status = useApiStatus();
  if (status === undefined || status.source === "live") return null;
  const offline = status.source === "error";
  return (
    <div
      role="status"
      className={cn(
        "mb-3 flex flex-wrap items-center gap-2 rounded-sm border px-3 py-2 text-[11.5px]",
        offline
          ? "border-[color:var(--semantic-critical)]/40 text-[color:var(--semantic-critical)]"
          : "border-[color:var(--semantic-medium)]/40 text-[color:var(--semantic-medium)]",
        className,
      )}
    >
      <WifiOff className="h-3.5 w-3.5" aria-hidden />
      <span className="font-medium uppercase tracking-wide">
        {offline ? "API offline" : status.source === "denied" ? "Access denied" : "No API session"}
      </span>
      <span className="text-muted">{status.detail}</span>
    </div>
  );
}

/** Small badge for one page's data source. */
export function ApiSourceBadge({ className }: { className?: string }) {
  const status = useApiStatus();
  const source = status?.source ?? "checking";
  const label =
    source === "live"
      ? "Live API"
      : source === "error"
        ? "API offline"
        : source === "denied"
          ? "Access denied"
          : source === "mock"
            ? "No session"
            : "Checking API…";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-sm border px-1.5 py-px text-[10px] font-medium uppercase tracking-wide",
        source === "live"
          ? "border-[color:var(--semantic-verified)]/40 text-[color:var(--semantic-verified)]"
          : "border-[color:var(--semantic-medium)]/40 text-[color:var(--semantic-medium)]",
        className,
      )}
      title={status?.detail}
    >
      {source === "checking" && <RefreshCw className="h-2.5 w-2.5 animate-spin" aria-hidden />}
      {label}
    </span>
  );
}
