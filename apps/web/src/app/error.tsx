"use client";

import Link from "next/link";
import { useEffect } from "react";
import { RotateCcw } from "lucide-react";
import { TracewardenMark } from "@/components/brand/tracewarden-mark";
import { Button } from "@/components/ui/button";

/**
 * Route-segment error boundary, themed to OBSIDIAN SIGNAL. The digest is
 * shown in mono so a support request can reference the exact failure.
 */
export default function ErrorBoundary({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // Surface for observability tooling; the UI never blames the user.
    console.error("Route render failed:", error);
  }, [error]);

  return (
    <div className="relative z-10 flex min-h-[70vh] flex-col items-center justify-center gap-6 px-6 text-center" role="alert">
      <div className="relative">
        <span
          className="absolute -inset-3 rounded-full border border-[color:var(--semantic-critical)]/30"
          aria-hidden
        />
        <TracewardenMark size={48} />
      </div>
      <div>
        <h2 className="font-display text-xl font-semibold tracking-tight">Trace interrupted</h2>
        <p className="mx-auto mt-2 max-w-md text-[13px] leading-relaxed text-secondary">
          This view failed to render. The rest of the workspace is unaffected - retry the view or
          return to the Command Center.
        </p>
        {error.message && (
          <p className="mx-auto mt-3 max-w-md break-words rounded-md border border-hairline bg-obsidian-900/70 p-2.5 text-left font-mono text-[11px] text-muted">
            {error.message}
          </p>
        )}
        {error.digest && (
          <p className="mt-2 font-mono text-[11px] text-muted">
            digest <span className="text-secondary">{error.digest}</span>
          </p>
        )}
      </div>
      <div className="flex flex-wrap items-center justify-center gap-3">
        <Button variant="primary" onClick={reset}>
          <RotateCcw className="mr-1.5 h-3.5 w-3.5" aria-hidden />
          Retry this view
        </Button>
        <Button asChild variant="secondary">
          <Link href="/overview/command-center">Return to Command Center</Link>
        </Button>
      </div>
    </div>
  );
}
