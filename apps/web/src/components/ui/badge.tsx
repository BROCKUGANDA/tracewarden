import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import type { Severity, VerificationStatus } from "@tracewarden/shared-types";
import { cn } from "@/lib/utils";

const badgeVariants = cva("inline-flex items-center gap-1 rounded-sm border px-1.5 py-0.5 text-[11px] font-medium leading-none", {
  variants: {
    variant: {
      neutral: "border-hairline text-secondary",
      signal: "border-signal/40 text-signal bg-signal/10",
      outline: "border-hairline text-muted",
      solid: "border-transparent bg-obsidian-700 text-[color:var(--wc-text-primary)]",
    },
  },
  defaultVariants: { variant: "neutral" },
});

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement>, VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

const SEVERITY_STYLE: Record<Severity, string> = {
  info: "border-[color:var(--semantic-neutral)]/40 text-[color:var(--semantic-neutral)]",
  low: "border-[color:var(--semantic-low)]/40 text-[color:var(--semantic-low)]",
  medium: "border-[color:var(--semantic-medium)]/40 text-[color:var(--semantic-medium)]",
  high: "border-[color:var(--semantic-high)]/40 text-[color:var(--semantic-high)]",
  critical: "border-[color:var(--semantic-critical)]/50 text-[color:var(--semantic-critical)] bg-[color:var(--semantic-critical)]/10",
};

export function SeverityBadge({ severity, className }: { severity: Severity; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-sm border px-1.5 py-0.5 text-[11px] font-medium uppercase leading-none tracking-wide", SEVERITY_STYLE[severity], className)}>
      <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-current" />
      {severity}
    </span>
  );
}

const VERIFY_STYLE: Record<VerificationStatus, string> = {
  pending: "text-[color:var(--semantic-neutral)]",
  verified: "text-[color:var(--semantic-verified)]",
  partially_verified: "text-[color:var(--semantic-medium)]",
  unsupported: "text-[color:var(--semantic-low)]",
  contradicted: "text-[color:var(--semantic-critical)]",
};

export function VerificationBadge({ status, className }: { status: VerificationStatus; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1 text-[11px] font-medium", VERIFY_STYLE[status], className)}>
      <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-current" />
      {status.replace(/_/g, " ")}
    </span>
  );
}

export function StatusDot({ status, label }: { label?: string; status: "healthy" | "degraded" | "offline" | "active" | "idle" | "deregistered" | "running" | "paused" | "completed" | "error" | "maintenance" | "available" | "connected" | "failing" | "blocked" | "proposed" | "approved" | "executing" | "done" | "enforced" | "draft" | "deprecated" | "open" | "triage" | "contained" | "resolved" | "invited" | "suspended" | "revoked" | "paused_wh" | "queued" | "analyzed" | "in_review" | "failed" }) {
  const color =
    status === "healthy" || status === "active" || status === "running" || status === "completed" || status === "connected" || status === "done" || status === "enforced" || status === "resolved" || status === "analyzed"
      ? "bg-[color:var(--semantic-verified)]"
      : status === "degraded" || status === "idle" || status === "paused" || status === "maintenance" || status === "failing" || status === "blocked" || status === "draft" || status === "triage" || status === "in_review" || status === "queued" || status === "invited" || status === "proposed"
        ? "bg-[color:var(--semantic-medium)]"
        : status === "offline" || status === "deregistered" || status === "error" || status === "suspended" || status === "revoked"
          ? "bg-[color:var(--semantic-critical)]"
          : "bg-[color:var(--semantic-neutral)]";
  return (
    <span className="inline-flex items-center gap-1.5 text-[12px]">
      <span aria-hidden className={cn("h-1.5 w-1.5 rounded-full", color)} />
      <span className="capitalize">{label ?? status.replace(/_/g, " ")}</span>
    </span>
  );
}
