import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent } from "@/components/ui/card";
import { SeverityBadge, StatusDot } from "@/components/ui/badge";
import { REMEDIATION_PLANS, OBSERVATION_WINDOW } from "@/lib/api";
import { utcStamp } from "@/lib/utils";

export const metadata = { title: "Remediation Plans" };

export default function RemediationPlansPage() {
  const columns: { status: "proposed" | "approved" | "executing" | "done" | "blocked"; label: string }[] = [
    { status: "proposed", label: "Proposed" },
    { status: "approved", label: "Approved" },
    { status: "executing", label: "Executing" },
    { status: "blocked", label: "Blocked" },
    { status: "done", label: "Done" },
  ];
  return (
    <div>
      <PageHeader eyebrow="Remediation" title="Remediation Plans" description="Fixes for incidents, tracked from proposal through approval and execution. Destructive steps require human approval (see Policy Library)." />
      <div className="mb-3">
        <SourceLabel source={{ label: "remediation/plans (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>

      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5" role="list" aria-label="Remediation board">
        {columns.map((col) => {
          const items = REMEDIATION_PLANS.filter((p) => p.status === col.status);
          return (
            <section key={col.status} aria-label={`${col.label} plans`} className="rounded-lg border border-hairline bg-obsidian-900/40">
              <header className="flex items-center justify-between border-b border-hairline px-3 py-2">
                <h2 className="font-display text-[12px] font-medium">{col.label}</h2>
                <span className="rounded-sm bg-obsidian-700 px-1.5 text-[10px] text-muted">{items.length}</span>
              </header>
              <div className="space-y-1.5 p-2" role="list">
                {items.map((p) => (
                  <Card key={p.id} role="listitem">
                    <CardContent className="space-y-1.5 p-2.5">
                      <div className="flex items-center justify-between gap-1">
                        <span className="font-mono text-[10px] text-muted">{p.id}</span>
                        <SeverityBadge severity={p.risk} />
                      </div>
                      <p className="text-[12px] leading-snug">{p.title}</p>
                      <p className="text-[10.5px] text-muted">{p.incidentId} · {p.owner}</p>
                      <div className="flex items-center gap-2">
                        <div className="h-1 flex-1 rounded-full bg-obsidian-700" aria-hidden>
                          <div className="h-full rounded-full bg-signal" style={{ width: `${(p.stepsDone / p.steps) * 100}%` }} />
                        </div>
                        <span className="text-[10px] tabular text-muted">
                          {p.stepsDone}/{p.steps}
                        </span>
                      </div>
                      <p className="text-[10px] text-muted">ETA {utcStamp(p.eta).slice(0, 10)}</p>
                    </CardContent>
                  </Card>
                ))}
                {items.length === 0 && <p className="px-2 py-4 text-center text-[11px] text-muted">None</p>}
              </div>
            </section>
          );
        })}
      </div>

      <p className="mt-3 flex items-center gap-2 text-[11px] text-muted">
        Board legend: <StatusDot status="executing" label="in progress" /> <StatusDot status="blocked" /> <StatusDot status="done" />
      </p>
    </div>
  );
}
