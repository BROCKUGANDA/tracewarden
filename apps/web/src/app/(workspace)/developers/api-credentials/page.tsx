import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusDot } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { API_CREDENTIALS, OBSERVATION_WINDOW } from "@/lib/api";
import { utcStamp } from "@/lib/utils";

export const metadata = { title: "API Credentials" };

export default function ApiCredentialsPage() {
  return (
    <div>
      <PageHeader eyebrow="Developers" title="API Credentials" description="Scoped API keys for programmatic access. Key material is shown once at creation; only the prefix is stored." />
      <div className="mb-3">
        <SourceLabel source={{ label: "credentials (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Keys</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Prefix</TableHead>
                <TableHead>Scopes</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Last used</TableHead>
                <TableHead>Created</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {API_CREDENTIALS.map((k) => (
                <TableRow key={k.id}>
                  <TableCell className="font-medium">{k.name}</TableCell>
                  <TableCell className="font-mono text-[11px] text-muted">{k.prefix}••••••••</TableCell>
                  <TableCell className="text-[11px] text-muted">{k.scopes.join(", ")}</TableCell>
                  <TableCell>
                    <StatusDot status={k.status === "active" ? "active" : "revoked"} />
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{k.lastUsed ? utcStamp(k.lastUsed) : "never"}</TableCell>
                  <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{utcStamp(k.createdAt).slice(0, 10)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
