"use client";

/**
 * Root error boundary: rendered when the root layout itself throws, so it
 * must own <html> and <body>. Styled inline against the OBSIDIAN SIGNAL
 * palette; globals.css is imported so tokens resolve.
 */
import "./globals.css";
import { TracewardenMark } from "@/components/brand/tracewarden-mark";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <html lang="en" className="dark" data-contrast="normal" suppressHydrationWarning>
      <body className="min-h-screen antialiased">
        <div className="flex min-h-screen flex-col items-center justify-center gap-6 px-6 text-center" role="alert">
          <TracewardenMark size={48} />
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
            className="h-10 rounded-md bg-[#37D9D0] px-5 text-[13px] font-medium text-[#080B12] transition-colors hover:bg-[#37D9D0]/90"
          >
            Restart TRACEWARDEN
          </button>
        </div>
      </body>
    </html>
  );
}
