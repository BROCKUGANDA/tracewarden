import Link from "next/link";
import { TracewardenLockup } from "@/components/brand/tracewarden-mark";
import { BrandSignal } from "@/components/brand/brand-signal";

/**
 * Auth layout: brand signal panel on the left, form surface on the right.
 * The 3D scene is client-only and WebGL-guarded inside BrandSignal; this
 * layout stays a server component.
 */
export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative z-10 grid min-h-screen lg:grid-cols-[1fr_1.1fr]">
      <aside
        aria-label="Brand"
        className="relative hidden flex-col justify-between overflow-hidden border-r border-hairline bg-obsidian-900/40 p-10 lg:flex"
      >
        <Link href="/" className="relative z-10 w-fit" aria-label="TRACEWARDEN home">
          <TracewardenLockup size={22} />
        </Link>
        <div className="pointer-events-none absolute inset-0 opacity-80">
          <BrandSignal className="absolute inset-0" />
        </div>
        <div className="relative z-10 max-w-sm">
          <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-signal">
            Evidence-grounded agent execution risk intelligence
          </p>
          <p className="mt-3 text-[13px] leading-relaxed text-secondary">
            Independent miners analyze agent traces. Independent validators verify the evidence,
            replay the remediation and score the work on chain.
          </p>
        </div>
      </aside>
      <main className="flex flex-col items-center justify-center px-6 py-14">
        {/* Mobile: the brand panel is hidden below lg, so keep a way home. */}
        <Link href="/" className="mb-8 lg:hidden" aria-label="TRACEWARDEN home">
          <TracewardenLockup size={18} />
        </Link>
        <div className="w-full max-w-md">{children}</div>
      </main>
    </div>
  );
}
