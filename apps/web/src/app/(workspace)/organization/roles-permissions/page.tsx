import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { ROLE_DEFINITIONS, OBSERVATION_WINDOW } from "@/lib/api";

export const metadata = { title: "Roles & Permissions" };

export default function RolesPermissionsPage() {
  return (
    <div>
      <PageHeader eyebrow="Organization" title="Roles & Permissions" description="Role-based access control. The sidebar hides items your role cannot access; these definitions are the source of truth." />
      <div className="mb-3">
        <SourceLabel source={{ label: "roles (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {ROLE_DEFINITIONS.map((r) => (
          <Card key={r.role}>
            <CardHeader>
              <div>
                <CardTitle className="capitalize">{r.role}</CardTitle>
                <CardDescription>{r.description}</CardDescription>
              </div>
              <span className="text-[11px] text-muted">{r.members} member{r.members === 1 ? "" : "s"}</span>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-1">
              {r.permissions.map((p) => (
                <Badge key={p} variant={p === "*" ? "signal" : "outline"}>
                  {p}
                </Badge>
              ))}
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
