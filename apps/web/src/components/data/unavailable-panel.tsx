import Link from "next/link";
import { Unplug } from "lucide-react";

/**
 * Rendered instead of a demo-fixture view for a normal (non-demo) workspace.
 * It never shows invented numbers: only what the API can actually serve is
 * linked from here.
 */
export function UnavailablePanel({ pathname }: { pathname: string }) {
  return (
    <section
      aria-labelledby="unavailable-title"
      className="panel mx-auto max-w-2xl rounded-lg p-6"
    >
      <div className="flex items-start gap-3">
        <Unplug className="mt-0.5 h-4 w-4 shrink-0 text-[color:var(--semantic-medium)]" aria-hidden />
        <div>
          <h1 id="unavailable-title" className="font-display text-lg font-semibold tracking-tight">
            No live data source for this view
          </h1>
          <p className="mt-1.5 text-[12.5px] leading-relaxed text-secondary">
            <span className="font-mono text-[11.5px]">{pathname}</span> is not connected to the
            TRACEWARDEN API yet, so this workspace does not show simulated data in its place.
          </p>
          <p className="mt-3 text-[12px] text-muted">Live views in this deployment:</p>
          <ul className="mt-1 grid gap-1 text-[12px] sm:grid-cols-2">
            <li><Link className="text-signal hover:underline" href="/investigate/trace-explorer">Trace Explorer</Link></li>
            <li><Link className="text-signal hover:underline" href="/investigate/incidents">Incidents</Link></li>
            <li><Link className="text-signal hover:underline" href="/organization/agents">Agent Registry</Link></li>
            <li><Link className="text-signal hover:underline" href="/developers/webhooks">Webhooks</Link></li>
            <li><Link className="text-signal hover:underline" href="/organization/usage-billing">Usage &amp; Billing</Link></li>
            <li><Link className="text-signal hover:underline" href="/settings/notifications">Notifications</Link></li>
            <li><Link className="text-signal hover:underline" href="/research/benchmark-foundry">Benchmark Foundry</Link></li>
          </ul>
        </div>
      </div>
    </section>
  );
}
