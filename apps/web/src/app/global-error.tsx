"use client";

/**
 * Root error boundary: rendered when the root layout itself throws, so it
 * must own <html> and <body>. Styled against the shared theme tokens;
 * globals.css is imported so tokens resolve.
 */
import "./globals.css";
import { SamuraiMark } from "@/components/brand/samurai-mark";

const THEME_INIT_SCRIPT = `(function(){try{var raw=localStorage.getItem("tracewarden-ui");var parsed=raw?JSON.parse(raw):null;var mode=(parsed&&parsed.state&&parsed.state.theme)||"dark";var light=mode==="light"||(mode==="system"&&window.matchMedia&&window.matchMedia("(prefers-color-scheme: light)").matches);var root=document.documentElement;root.dataset.theme=light?"light":"dark";root.classList.toggle("dark",!light);root.style.colorScheme=light?"light":"dark";}catch(e){}})();`;

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <html lang="en" className="dark" data-theme="dark" data-contrast="normal" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="min-h-screen antialiased">
        <div className="relative z-10 flex min-h-screen flex-col items-center justify-center gap-6 px-6 text-center" role="alert">
          <SamuraiMark size={48} />
          <div>
            <h1 className="font-display text-xl font-semibold tracking-tight">Signal lost</h1>
            <p className="mx-auto mt-2 max-w-md text-[13px] leading-relaxed text-secondary">
              The application failed to start. Retry below; if the failure persists, check the
              service status or reload the page.
            </p>
            {error.digest && (
              <p className="mt-3 font-mono text-[11px] text-muted">
                digest <span className="text-secondary">{error.digest}</span>
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={reset}
            className="h-10 rounded-md bg-signal px-5 text-[13px] font-medium text-obsidian-950 transition-colors hover:bg-signal/90"
          >
            Restart TRACEWARDEN
          </button>
        </div>
      </body>
    </html>
  );
}
