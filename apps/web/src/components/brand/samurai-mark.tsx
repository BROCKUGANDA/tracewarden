import { cn } from "@/lib/utils";

/**
 * Brand mark - kabuto (samurai helmet) coin, used for the TRACEWARDEN
 * platform and its SAMURAI subnet on Bittensor.
 *
 * WSB-icon language: a bold mascot centered on a colored rounded square,
 * readable at 16px. The helmet carries an obsidian visor with two signal-cyan
 * lens glints (the observation motif) and a crescent maedate crest. The
 * `signal` variant adds a restrained pulse on the visor glints.
 */
export function SamuraiMark({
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
      <defs>
        <linearGradient id="samurai-bg" x1="32" y1="2" x2="32" y2="62" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#FF526B" />
          <stop offset="1" stopColor="#C7366F" />
        </linearGradient>
      </defs>
      {/* Coin-style rounded square */}
      <rect x="2" y="2" width="60" height="60" rx="15" fill="url(#samurai-bg)" />
      {/* Maedate: crescent crest */}
      <path d="M40.5 13.5 A10.5 10.5 0 0 0 23.5 13.5 A13 13 0 0 1 40.5 13.5 Z" fill="#F6F9FC" />
      {/* Kabuto dome */}
      <path d="M32 12 C20.5 12 12.5 21.5 12.5 35 L12.5 39 L51.5 39 L51.5 35 C51.5 21.5 43.5 12 32 12 Z" fill="#F6F9FC" />
      {/* Fukigaeshi (side flares) */}
      <path d="M13 33.5 L5.5 27.5 L13 25.5 Z" fill="#F6F9FC" />
      <path d="M51 33.5 L58.5 27.5 L51 25.5 Z" fill="#F6F9FC" />
      {/* Visor slit with signal-cyan lens glints */}
      <rect x="16" y="28" width="32" height="9.5" rx="4.75" fill="#0C1220" />
      <rect x="20" y="30.6" width="8.2" height="4.3" rx="2.15" fill="#37D9D0" className={animated ? "tw-mark-core" : undefined} />
      <rect x="35.8" y="30.6" width="8.2" height="4.3" rx="2.15" fill="#37D9D0" />
      {/* Rim */}
      <rect x="10" y="38.5" width="44" height="5" rx="2.5" fill="#F6F9FC" />
      {/* Shikoro (neck-guard chevrons) */}
      <path d="M20 47.5 L32 54 L44 47.5" stroke="#F6F9FC" strokeWidth="3.4" strokeLinecap="round" strokeLinejoin="round" opacity="0.6" />
      <path d="M24.5 54.5 L32 58.5 L39.5 54.5" stroke="#F6F9FC" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" opacity="0.35" />
    </svg>
  );
}

/** Mark + wordmark lockup for headers and the landing page. */
export function SamuraiLockup({
  size = 20,
  className,
}: {
  size?: number;
  className?: string;
}) {
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <SamuraiMark size={size} />
      <span className="font-display font-semibold tracking-[0.18em] text-[color:var(--wc-text-primary)]">
        TRACEWARDEN
      </span>
    </span>
  );
}
