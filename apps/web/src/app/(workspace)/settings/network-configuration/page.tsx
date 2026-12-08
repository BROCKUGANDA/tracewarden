"use client";

import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useSessionStore } from "@/stores/session";
import { NETWORK_CONFIG, OBSERVATION_WINDOW, type Role } from "@/lib/api";

const ROLES: Role[] = ["owner", "admin", "analyst", "developer", "viewer"];

export default function NetworkConfigurationPage() {
  const role = useSessionStore((s) => s.session?.role ?? "viewer");
  const setRole = useSessionStore((s) => s.setRole);
  return (
    <div>
      <PageHeader eyebrow="Settings" title="Network Configuration" description="Endpoints and subnet parameters. Values are read from environment variables at build time." />
      <div className="mb-3">
        <SourceLabel source={{ label: "config (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>
      <div className="grid max-w-3xl gap-3">
        <Card>
          <CardHeader>
            <CardTitle>Endpoints</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            <table className="w-full text-[12px]">
              <caption className="sr-only">Network configuration values</caption>
              <thead>
                <tr className="border-b border-hairline text-[10.5px] uppercase tracking-wider text-muted">
                  <th scope="col" className="px-4 py-2 text-left">Setting</th>
                  <th scope="col" className="px-4 py-2 text-left">Env var</th>
                  <th scope="col" className="px-4 py-2 text-left">Value</th>
                </tr>
              </thead>
              <tbody>
                {NETWORK_CONFIG.map((c) => (
                  <tr key={c.id} className="border-b border-hairline last:border-0">
                    <td className="px-4 py-2">{c.label}</td>
                    <td className="px-4 py-2 font-mono text-[10.5px] text-muted">{c.env}</td>
                    <td className="px-4 py-2 font-mono text-[11px]">{c.value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Preview role</CardTitle>
              <CardDescription>Change the active role to preview permission-aware navigation. Privileged items hide for non-admin roles.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <div className="w-48">
              <Select value={role} onValueChange={(v) => setRole(v as Role)}>
                <SelectTrigger aria-label="Preview role">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {ROLES.map((r) => (
                    <SelectItem key={r} value={r}>
                      {r}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
