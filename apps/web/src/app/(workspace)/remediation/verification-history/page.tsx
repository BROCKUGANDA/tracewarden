import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { VerificationBadge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { VERIFICATIONS, OBSERVATION_WINDOW } from "@/lib/api";
import { utcStamp } from "@/lib/utils";
import type { VerificationStatus } from "@tracewarden/shared-types";

export const metadata = { title: "Verification History" };

export default function VerificationHistoryPage() {
  const counts = VERIFICATIONS.reduce<Record<string, number>>((acc, v) => {
    acc[v.status] = (acc[v.status] ?? 0) + 1;
    return acc;
  }, {});
  const statuses: VerificationStatus[] = ["verified", "partially_verified", "unsupported", "contradicted", "pending"];
  return (
    <div>
      <PageHeader eyebrow="Remediation" title="Verification History" description="How validator verification judged each miner finding. A finding only counts toward precision once it is verified." />
      <div className="mb-3">
        <SourceLabel source={{ label: "verification/records (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>

      <div className="mb-4 grid gap-3 sm:grid-cols-5">
        {statuses.map((s) => (
          <Card key={s}>
            <CardContent className="py-3">
              <VerificationBadge status={s} />
              <p className="mt-1 font-display text-[20px] tabular">{counts[s] ?? 0}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Verification records</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Record</TableHead>
                <TableHead>Finding</TableHead>
                <TableHead>Trace</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Verifier</TableHead>
                <TableHead>Evidence checked</TableHead>
                <TableHead>Checked at</TableHead>
                <TableHead>Note</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {VERIFICATIONS.map((v) => (
                <TableRow key={v.id}>
                  <TableCell className="font-mono text-[11px]">{v.id}</TableCell>
                  <TableCell className="font-mono text-[11px] text-muted">{v.findingId}</TableCell>
                  <TableCell className="font-mono text-[11px]">{v.traceId}</TableCell>
                  <TableCell>
                    <VerificationBadge status={v.status} />
                  </TableCell>
                  <TableCell className="text-[11.5px]">{v.verifier}</TableCell>
                  <TableCell className="tabular">{v.evidenceChecked}</TableCell>
                  <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{utcStamp(v.checkedAt)}</TableCell>
                  <TableCell className="max-w-[260px] text-[11px] text-muted">{v.note}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
