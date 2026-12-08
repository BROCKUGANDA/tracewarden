import Link from "next/link";
import { TracewardenMark } from "@/components/brand/tracewarden-mark";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <div className="relative z-10 flex min-h-screen flex-col items-center justify-center gap-5 px-6 text-center">
      <div className="relative">
        <span className="absolute -inset-3 rounded-full border border-hairline" aria-hidden />
        <TracewardenMark size={48} />
      </div>
      <div>
        <h1 className="font-display text-2xl font-semibold tracking-tight">Signal lost</h1>
        <p className="mx-auto mt-2 max-w-md text-[13px] leading-relaxed text-secondary">
          This route does not exist in the TRACEWARDEN workspace. It may have moved, or your role
          may not have access.
        </p>
        <p className="mt-3 font-mono text-[11px] text-muted">404 · route not resolved</p>
      </div>
      <div className="flex flex-wrap items-center justify-center gap-3">
        <Button asChild variant="primary">
          <Link href="/overview/command-center">Return to Command Center</Link>
        </Button>
        <Button asChild variant="secondary">
          <Link href="/">Go to the landing page</Link>
        </Button>
      </div>
    </div>
  );
}
