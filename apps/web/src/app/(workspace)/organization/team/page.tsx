import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusDot } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { TEAM_MEMBERS, OBSERVATION_WINDOW } from "@/lib/api";
import { relativeTime } from "@/lib/utils";
import { ShieldCheck } from "lucide-react";

export const metadata = { title: "Team" };

export default function TeamPage() {
  return (
    <div>
      <PageHeader eyebrow="Organization" title="Team" description="Members of this organization and their roles. Managing members requires the owner or admin role." />
      <div className="mb-3">
        <SourceLabel source={{ label: "members (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Members · {TEAM_MEMBERS.length}</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Email</TableHead>
                <TableHead>Role</TableHead>
                <TableHead>MFA</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Last active</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {TEAM_MEMBERS.map((m) => (
                <TableRow key={m.id}>
                  <TableCell className="font-medium">{m.name}</TableCell>
                  <TableCell className="text-[11.5px] text-muted">{m.email}</TableCell>
                  <TableCell className="capitalize text-[11.5px]">{m.role}</TableCell>
                  <TableCell>{m.mfa ? <ShieldCheck className="h-3.5 w-3.5 text-[color:var(--semantic-verified)]" aria-label="MFA enabled" /> : <span className="text-[11px] text-[color:var(--semantic-medium)]">off</span>}</TableCell>
                  <TableCell>
                    <StatusDot status={m.status} />
                  </TableCell>
                  <TableCell className="text-[11px] text-muted">{relativeTime(m.lastActive)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
