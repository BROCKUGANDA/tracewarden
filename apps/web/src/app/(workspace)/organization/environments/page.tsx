import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { StatusDot } from "@/components/ui/badge";
import { ENVIRONMENTS, OBSERVATION_WINDOW } from "@/lib/api";

export const metadata = { title: "Environments" };

export default function EnvironmentsPage() {
  return (
    <div>
      <PageHeader eyebrow="Organization" title="Environments" description="Where the workspace runs. The development environment points at a local API at http://localhost:8000." />
      <div className="mb-3">
        <SourceLabel source={{ label: "environments (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Deployments</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Environment</TableHead>
                <TableHead>API URL</TableHead>
                <TableHead>Region</TableHead>
                <TableHead>Version</TableHead>
                <TableHead>Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {ENVIRONMENTS.map((e) => (
                <TableRow key={e.id}>
                  <TableCell className="font-medium">{e.name}</TableCell>
                  <TableCell className="font-mono text-[11px]">{e.apiUrl}</TableCell>
                  <TableCell className="font-mono text-[11px] text-muted">{e.region}</TableCell>
                  <TableCell className="font-mono text-[11px]">{e.version}</TableCell>
                  <TableCell>
                    <StatusDot status={e.status} />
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
