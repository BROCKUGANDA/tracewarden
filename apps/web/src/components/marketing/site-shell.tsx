"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Menu, X } from "lucide-react";
import { SamuraiLockup } from "@/components/brand/samurai-mark";
import { Button } from "@/components/ui/button";
import { ThemeToggle } from "@/components/ui/theme-toggle";

/**
 * Shared chrome for the public (non-workspace) pages: landing, invest, FAQ
 * and legal. Provides an accessible responsive header with a disclosure
 * mobile menu, and a footer with legal links and the live testnet identity.
 */

const NAV_LINKS = [
  { href: "/invest", label: "Stake in SAMURAI" },
  { href: "/faq", label: "FAQ" },
  { href: "/research/signature-demo", label: "Signature demo" },
  { href: "/legal/privacy", label: "Privacy" },
] as const;

export function SiteShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButtonRef = useRef<HTMLButtonElement>(null);

  // Close the mobile menu on navigation and return focus to its trigger.
  useEffect(() => {
    setMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMenuOpen(false);
        menuButtonRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [menuOpen]);

  return (
    <div className="relative z-10 flex min-h-screen flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-signal focus:px-3 focus:py-2 focus:text-obsidian-950"
      >
        Skip to main content
      </a>
      <header className="sticky top-0 z-40 flex h-16 items-center justify-between border-b border-hairline bg-obsidian-950/85 px-4 backdrop-blur sm:px-6">
        <Link
          href="/"
          className="rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
          aria-label="TRACEWARDEN home"
        >
          <SamuraiLockup size={22} />
        </Link>

        <div className="flex items-center gap-1">
          <ThemeToggle />
          <nav aria-label="Primary" className="hidden items-center gap-1 md:flex">
            {NAV_LINKS.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                aria-current={pathname === link.href ? "page" : undefined}
                className={`rounded px-2.5 py-1.5 text-[13px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal ${
                  pathname === link.href
                    ? "text-[color:var(--wc-text-primary)]"
                    : "text-secondary hover:text-[color:var(--wc-text-primary)]"
                }`}
              >
                {link.label}
              </Link>
            ))}
            <Button asChild variant="ghost" className="ml-1">
              <Link href="/login">Sign in</Link>
            </Button>
            <Button asChild variant="primary">
              <Link href="/overview/command-center">Open workspace</Link>
            </Button>
          </nav>

          <button
            ref={menuButtonRef}
            type="button"
            onClick={() => setMenuOpen((open) => !open)}
            aria-expanded={menuOpen}
            aria-controls="mobile-nav"
            className="inline-flex h-9 w-9 items-center justify-center rounded-md text-secondary transition-colors hover:bg-obsidian-800 hover:text-[color:var(--wc-text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal md:hidden"
          >
            <span className="sr-only">{menuOpen ? "Close menu" : "Open menu"}</span>
            {menuOpen ? <X className="h-5 w-5" aria-hidden /> : <Menu className="h-5 w-5" aria-hidden />}
          </button>
        </div>
      </header>

      {menuOpen ? (
        <nav
          id="mobile-nav"
          aria-label="Mobile"
          className="fixed inset-x-0 top-16 z-40 border-b border-hairline bg-obsidian-950/95 px-4 py-3 backdrop-blur md:hidden"
        >
          <ul className="flex flex-col gap-1">
            {NAV_LINKS.map((link) => (
              <li key={link.href}>
                <Link
                  href={link.href}
                  aria-current={pathname === link.href ? "page" : undefined}
                  className={`block rounded px-3 py-2.5 text-[14px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal ${
                    pathname === link.href
                      ? "bg-obsidian-800 text-[color:var(--wc-text-primary)]"
                      : "text-secondary hover:bg-obsidian-800/70 hover:text-[color:var(--wc-text-primary)]"
                  }`}
                >
                  {link.label}
                </Link>
              </li>
            ))}
            <li className="mt-2 grid grid-cols-2 gap-2">
              <Button asChild variant="secondary">
                <Link href="/login">Sign in</Link>
              </Button>
              <Button asChild variant="primary">
                <Link href="/overview/command-center">Open workspace</Link>
              </Button>
            </li>
          </ul>
        </nav>
      ) : null}

      <main id="main" className="flex-1">
        {children}
      </main>

      <footer className="border-t border-hairline px-4 py-8 sm:px-6">
        <div className="mx-auto grid w-full max-w-7xl gap-6 text-[12px] text-muted sm:grid-cols-2 lg:grid-cols-4">
          <div className="sm:col-span-2 lg:col-span-1">
            <span className="inline-flex items-center gap-2">
              <SamuraiLockup size={16} />
            </span>
            <p className="mt-3 max-w-sm leading-relaxed">
              Decentralized AI-agent security intelligence on Bittensor. Evidence-grounded analysis,
              independently evaluated and scored on chain.
            </p>
          </div>
          <nav aria-label="Product">
            <h2 className="font-mono text-[11px] uppercase tracking-[0.16em] text-secondary">Product</h2>
            <ul className="mt-3 space-y-2">
              <li><Link className="hover:text-[color:var(--wc-text-primary)]" href="/overview/command-center">Workspace</Link></li>
              <li><Link className="hover:text-[color:var(--wc-text-primary)]" href="/research/signature-demo">Signature demo</Link></li>
              <li><Link className="hover:text-[color:var(--wc-text-primary)]" href="/invest">Stake in SAMURAI</Link></li>
              <li><Link className="hover:text-[color:var(--wc-text-primary)]" href="/faq">FAQ</Link></li>
            </ul>
          </nav>
          <nav aria-label="Network">
            <h2 className="font-mono text-[11px] uppercase tracking-[0.16em] text-secondary">Network</h2>
            <ul className="mt-3 space-y-2 font-mono text-[11.5px]">
              <li>Devnet netuid <span className="text-signal">3</span></li>
              <li>UID <span className="text-signal">276</span></li>
              <li className="break-all">SAMU 0x4a9b3ac30ce2d7da963010cdb6a2d55e58d14bf7</li>
              <li className="break-all">5GuRswcCUpJGSvaGQu9hhpBm9HEcJDHzXKJY5Xv4ehQhHKHH</li>
            </ul>
          </nav>
          <nav aria-label="Legal">
            <h2 className="font-mono text-[11px] uppercase tracking-[0.16em] text-secondary">Legal</h2>
            <ul className="mt-3 space-y-2">
              <li><Link className="hover:text-[color:var(--wc-text-primary)]" href="/legal/privacy">Privacy policy</Link></li>
              <li><Link className="hover:text-[color:var(--wc-text-primary)]" href="/legal/terms">Terms of service</Link></li>
              <li><Link className="hover:text-[color:var(--wc-text-primary)]" href="/faq">FAQ</Link></li>
            </ul>
          </nav>
        </div>
        <div className="mx-auto mt-8 w-full max-w-7xl border-t border-hairline pt-4 text-[11px] leading-relaxed text-muted">
          The SAMURAI subnet is proven on Bittensor devnet (netuid 3) in demonstration mode: analysis,
          benchmarks and economics are real implementations with clearly-labeled local adapters;
          testnet TAO and alpha carry no monetary value. Nothing on this site is financial advice.
          © 2026 TRACEWARDEN · 2026 Bittensor Global Hackathon, Track 1.
        </div>
      </footer>
    </div>
  );
}
