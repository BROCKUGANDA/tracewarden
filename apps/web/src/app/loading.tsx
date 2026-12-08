import { TracewardenMark } from "@/components/brand/tracewarden-mark";

/** Root route loading state: brand signal handshake. */
export default function RootLoading() {
  return (
    <div className="relative z-10 flex min-h-screen flex-col items-center justify-center gap-5" role="status" aria-live="polite">
      <TracewardenMark size={44} animated />
      <div className="text-center">
        <p className="font-display text-sm font-medium tracking-wide">Establishing secure channel</p>
        <p className="mt-1 font-mono text-[11px] text-muted">TRACEWARDEN · authenticating observation layer</p>
      </div>
      <div className="h-0.5 w-48 overflow-hidden rounded-full bg-obsidian-800" aria-hidden>
        <div className="h-full w-1/3 animate-pulse-signal rounded-full bg-signal" />
      </div>
    </div>
  );
}
