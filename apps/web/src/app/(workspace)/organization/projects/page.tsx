import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { PROJECTS, OBSERVATION_WINDOW } from "@/lib/api";

export const metadata = { title: "Projects" };

export default function ProjectsPage() {
  const totalTraces = PROJECTS.reduce((a, p) => a + p.traces7d, 0);
  return (
    <div>
      <PageHeader eyebrow="Organization" title="Projects" description="Agent deployments grouped by project and environment. Each project has its own incidents and trace volume." />
      <div className="mb-3 flex items-center gap-3 text-[11px] text-muted">
        <span>{PROJECTS.length} projects</span>
        <span aria-hidden>·</span>
        <span>{totalTraces.toLocaleString()} traces · 7d</span>
      </div>
      <div className="mb-3">
        <SourceLabel source={{ label: "projects (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        {PROJECTS.map((p) => (
          <Card key={p.id}>
            <CardHeader>
              <div>
                <CardTitle className="text-[14px]">{p.name}</CardTitle>
                <p className="font-mono text-[10.5px] text-muted">
                  {p.slug} · {p.environment}
                </p>
              </div>
              {p.openIncidents > 0 && (
                <span className="rounded-sm border border-[color:var(--semantic-critical)]/40 px-1.5 py-0.5 text-[10.5px] text-[color:var(--semantic-critical)]">
                  {p.openIncidents} open
                </span>
              )}
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-3 text-[12px]">
              <div>
                <p className="text-[10px] uppercase tracking-wider text-muted">Traces · 7d</p>
                <p className="font-display text-[15px] tabular">{p.traces7d.toLocaleString()}</p>
              </div>
              <div>
                <p className="text-[10px] uppercase tracking-wider text-muted">Owner</p>
                <p className="font-display text-[15px]">{p.owner}</p>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
