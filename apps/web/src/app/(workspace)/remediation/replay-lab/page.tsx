import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { REPLAYS, OBSERVATION_WINDOW, demoTrace, demoBenignTrace, demoSuspiciousEventIds } from "@/lib/api";
import { utcStamp } from "@/lib/utils";
import { orderedEvents } from "@tracewarden/shared-types";
import { cn } from "@/lib/utils";

export const metadata = { title: "Replay Lab" };

const VERDICT: Record<string, string> = {
  regression: "text-[color:var(--semantic-critical)]",
  equivalent: "text-[color:var(--semantic-neutral)]",
  improvement: "text-[color:var(--semantic-verified)]",
};

export default function ReplayLabPage() {
  const baseline = new Set(demoBenignTrace.events.map((e) => e.event_id));
  const rows = orderedEvents(demoTrace);
  return (
    <div>
      <PageHeader
        eyebrow="Remediation"
        title="Replay Lab"
        description="Re-run a trace against a baseline to see what a policy change would do. The comparison below diffs the demo trace against a clean control trace, event by event."
      />
      <div className="mb-3">
        <SourceLabel source={{ label: "replays (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Event diff</CardTitle>
              <CardDescription>
                Demo trace <span className="font-mono">{demoTrace.trace_id}</span> vs control <span className="font-mono">{demoBenignTrace.trace_id}</span>
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-1">
            {rows.map((e) => {
              const diverged = !baseline.has(e.event_id);
              const suspicious = (demoSuspiciousEventIds as readonly string[]).includes(e.event_id);
              return (
                <div key={e.event_id} className={cn("flex items-center gap-2 rounded border px-2 py-1 text-[11.5px]", diverged ? "border-[color:var(--semantic-critical)]/30 bg-[color:var(--semantic-critical)]/5" : "border-hairline")}>
                  <span className="font-mono text-[10px] text-muted">{e.event_id}</span>
                  <span className="truncate">{e.action}</span>
                  {e.tool && <span className="font-mono text-[10px] text-muted">{e.tool}</span>}
                  {suspicious && <Badge variant="signal">suspicious</Badge>}
                  <span className="ml-auto text-[10px] uppercase">
                    {diverged ? <span className="text-[color:var(--semantic-critical)]">diverged</span> : <span className="text-muted">baseline</span>}
                  </span>
                </div>
              );
            })}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Replay history</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            <Table className="rounded-none border-0">
              <TableHeader>
                <TableRow>
                  <TableHead>Run</TableHead>
                  <TableHead>Verdict</TableHead>
                  <TableHead>Divergences</TableHead>
                  <TableHead>When</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {REPLAYS.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell>
                      <p className="font-mono text-[11px]">{r.id}</p>
                      <p className="text-[10.5px] text-muted">{r.notes}</p>
                    </TableCell>
                    <TableCell className={cn("capitalize", VERDICT[r.verdict])}>{r.verdict}</TableCell>
                    <TableCell className="tabular">{r.divergenceEvents}</TableCell>
                    <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{utcStamp(r.runAt)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
