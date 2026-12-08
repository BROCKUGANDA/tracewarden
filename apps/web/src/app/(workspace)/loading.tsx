import { TracewardenMark } from "@/components/brand/tracewarden-mark";

/**
 * Workspace route-transition loading state. Renders inside the app shell, so
 * it loads the content region rather than the whole screen.
 */
export default function WorkspaceLoading() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-4" role="status" aria-live="polite">
      <TracewardenMark size={32} animated />
      <div className="h-0.5 w-40 overflow-hidden rounded-full bg-obsidian-800" aria-hidden>
        <div className="h-full w-1/3 animate-pulse-signal rounded-full bg-signal" />
      </div>
      <p className="font-mono text-[11px] text-muted">Loading view…</p>
    </div>
  );
}
