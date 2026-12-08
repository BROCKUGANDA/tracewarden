import { cn } from "@/lib/utils";

/**
 * TRACEWARDEN brand mark - OBSIDIAN SIGNAL identity.
 *
 * Geometry per the design spec: a faceted shield silhouette, a central
 * observation point, two trace paths (cyan inbound, violet outbound) and
 * small network nodes at the trace bends. Legible at 16px and up; the
 * `signal` variant adds a restrained pulse on the observation point.
 */
export function TracewardenMark({
  size = 20,
  animated = false,
  className,
  title,
}: {
  size?: number;
  animated?: boolean;
  className?: string;
  title?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      role={title ? "img" : "presentation"}
      aria-hidden={title ? undefined : true}
      className={cn("shrink-0", animated && "tw-mark-live", className)}
    >
      {title ? <title>{title}</title> : null}
      {/* Faceted shield */}
      <path
        d="M32 4 L53 13 V32 L32 60 L11 32 V13 Z"
        fill="#0C1220"
        stroke="#A7B4C8"
        strokeWidth="2.5"
        strokeLinejoin="round"
      />
      {/* Inner shield facet hint */}
      <path d="M32 12 L45 17.5 V31 L32 48 L19 31 V17.5 Z" stroke="#223149" strokeWidth="1.5" strokeLinejoin="round" />
      {/* Inbound trace (cyan) */}
      <path d="M15 21 H24 V29 H27.5" stroke="#37D9D0" strokeWidth="2" strokeLinejoin="round" fill="none" />
      <circle cx="15" cy="21" r="2" fill="#37D9D0" />
      <circle cx="24" cy="21" r="1.6" fill="#37D9D0" opacity="0.7" />
      {/* Outbound trace (violet) */}
      <path d="M36.5 29 H40 V38 H47" stroke="#8A75FF" strokeWidth="2" strokeLinejoin="round" fill="none" />
      <circle cx="47" cy="38" r="2" fill="#8A75FF" />
      <circle cx="40" cy="38" r="1.6" fill="#8A75FF" opacity="0.7" />
      {/* Central observation point */}
      <circle cx="32" cy="29" r="8" stroke="#37D9D0" strokeWidth="1.2" strokeDasharray="2.4 3" opacity="0.55" />
      <circle cx="32" cy="29" r="3.6" fill="#37D9D0" className={animated ? "tw-mark-core" : undefined} />
    </svg>
  );
}

/** Mark + wordmark lockup for headers and the landing page. */
export function TracewardenLockup({
  size = 20,
  className,
}: {
  size?: number;
  className?: string;
}) {
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <TracewardenMark size={size} />
      <span className="font-display font-semibold tracking-[0.18em] text-[color:var(--wc-text-primary)]">
        TRACEWARDEN
      </span>
    </span>
  );
}
