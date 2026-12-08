import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { AUDIT_LOG, OBSERVATION_WINDOW } from "@/lib/api";
import { utcStamp } from "@/lib/utils";

export const metadata = { title: "Audit Center" };

export default function AuditCenterPage() {
  return (
    <div>
      <PageHeader eyebrow="Organization" title="Audit Center" description="Every security-relevant action in the organization, with actor, target, source IP and outcome. Append-only." />
      <div className="mb-3">
        <SourceLabel source={{ label: "audit/log (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Audit log · {AUDIT_LOG.length} entries</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Time</TableHead>
                <TableHead>Actor</TableHead>
                <TableHead>Action</TableHead>
                <TableHead>Target</TableHead>
                <TableHead>IP</TableHead>
                <TableHead>Result</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {AUDIT_LOG.map((a) => (
                <TableRow key={a.id}>
                  <TableCell className="whitespace-nowrap font-mono text-[10.5px] text-muted">{utcStamp(a.at)}</TableCell>
                  <TableCell className="text-[11.5px]">{a.actor}</TableCell>
                  <TableCell className="font-mono text-[11px]">{a.action}</TableCell>
                  <TableCell className="font-mono text-[11px] text-muted">{a.target}</TableCell>
                  <TableCell className="font-mono text-[11px] text-muted">{a.ip}</TableCell>
                  <TableCell>
                    <span className={a.result === "success" ? "text-[11px] text-[color:var(--semantic-verified)]" : "text-[11px] text-[color:var(--semantic-critical)]"}>{a.result}</span>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
