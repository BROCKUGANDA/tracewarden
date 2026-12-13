"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { relativeTime, utcStamp } from "@/lib/utils";
import { useSessionStore } from "@/stores/session";

interface Credential {
  id: string;
  created_at: string;
  updated_at: string;
  name: string;
  prefix: string;
  scopes: string[];
  last_used_at: string | null;
  expires_at: string | null;
  revoked_at: string | null;
}

interface CreatedCredential extends Credential {
  api_key: string;
}

const AVAILABLE_SCOPES = [
  "api:read", "api:write",
  "traces:read", "traces:write",
  "agents:read", "agents:write",
  "findings:read", "findings:write",
  "credentials:read", "credentials:write",
  "organizations:read", "organizations:write",
  "benchmarks:read", "benchmarks:write",
  "policies:read", "policies:write",
  "incidents:read", "incidents:write",
  "audit:read", "usage:read",
  "webhooks:read", "webhooks:write",
  "billing:read", "billing:write",
];

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

function credentialStatus(c: Credential): string {
  if (c.revoked_at) return "revoked";
  if (c.expires_at && Date.parse(c.expires_at) <= Date.now()) return "expired";
  return "active";
}

export function ApiCredentialsView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const role = useSessionStore((s) => s.session?.role ?? "viewer");
  const canManage = role === "owner" || role === "admin";
  const queryClient = useQueryClient();

  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<string[]>(["traces:read", "findings:read"]);
  const [created, setCreated] = useState<CreatedCredential | null>(null);
  const [copied, setCopied] = useState(false);

  const credentials = useQuery({
    queryKey: ["credentials", apiStatus?.mode],
    enabled: live,
    queryFn: () => liveRequest<Credential[]>("/v1/api-credentials"),
  });

  const create = useMutation({
    mutationFn: () =>
      liveRequest<CreatedCredential>("/v1/api-credentials", {
        method: "POST",
        body: JSON.stringify({ name: name.trim(), scopes }),
      }),
    onSuccess: async (credential) => {
      setCreated(credential);
      setName("");
      setCopied(false);
      await queryClient.invalidateQueries({ queryKey: ["credentials"] });
    },
  });

  const revoke = useMutation({
    mutationFn: (id: string) =>
      liveRequest<Credential>(`/v1/api-credentials/${encodeURIComponent(id)}/revoke`, { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["credentials"] }),
  });

  const rows = credentials.data ?? [];

  return (
    <div>
      <PageHeader
        eyebrow="Developers"
        title="API Credentials"
        description="Least-privilege keys for the TRACEWARDEN API. A key is shown once at creation; only its hash and prefix are stored."
      />
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/api-credentials")} />
      </div>

      {credentials.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Credentials could not be loaded: {errorText(credentials.error)}
        </p>
      )}

      {created && (
        <Card className="mb-4 border-[color:var(--semantic-verified)]/40">
          <CardHeader>
            <CardTitle>New key · {created.name}</CardTitle>
            <CardDescription>Copy it now. It cannot be shown again.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap items-center gap-2">
            <code className="min-w-0 flex-1 break-all rounded-md border border-hairline bg-obsidian-950 px-3 py-2 font-mono text-[11.5px]">
              {created.api_key}
            </code>
            <Button
              variant="secondary"
              onClick={() => {
                if (typeof navigator !== "undefined" && navigator.clipboard) {
                  void navigator.clipboard.writeText(created.api_key).then(() => setCopied(true));
                }
              }}
            >
              <Copy className="h-3.5 w-3.5" aria-hidden /> {copied ? "Copied" : "Copy"}
            </Button>
            <Button variant="ghost" onClick={() => setCreated(null)}>
              Done
            </Button>
          </CardContent>
        </Card>
      )}

      {canManage && (
        <Card className="mb-4">
          <CardHeader>
            <CardTitle>Create a credential</CardTitle>
            <CardDescription>Grant only the scopes the integration needs.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="max-w-sm">
              <label htmlFor="credential-name" className="text-[11px] font-medium text-secondary">Name</label>
              <Input id="credential-name" value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <fieldset>
              <legend className="text-[11px] font-medium text-secondary">Scopes</legend>
              <div className="mt-1 grid gap-1 sm:grid-cols-3 lg:grid-cols-4">
                {AVAILABLE_SCOPES.map((scope) => (
                  <label key={scope} className="flex items-center gap-1.5 text-[11px] text-secondary">
                    <input
                      type="checkbox"
                      checked={scopes.includes(scope)}
                      onChange={(e) =>
                        setScopes((current) =>
                          e.target.checked ? [...current, scope] : current.filter((s) => s !== scope),
                        )
                      }
                    />
                    <span className="font-mono">{scope}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <Button
              variant="primary"
              disabled={create.isPending || !live || !name.trim() || scopes.length === 0}
              onClick={() => create.mutate()}
            >
              {create.isPending ? "Creating…" : "Create key"}
            </Button>
            {create.isError && (
              <p className="text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
                Create failed: {errorText(create.error)}
              </p>
            )}
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Credentials · {rows.length}</CardTitle>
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
                {canManage && <TableHead className="text-right">Actions</TableHead>}
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((c) => {
                const status = credentialStatus(c);
                return (
                  <TableRow key={c.id}>
                    <TableCell className="font-medium">{c.name}</TableCell>
                    <TableCell className="font-mono text-[11px] text-muted">{c.prefix}…</TableCell>
                    <TableCell className="max-w-[320px] text-[10.5px] text-muted">{c.scopes.join(", ")}</TableCell>
                    <TableCell>
                      <Badge>{status}</Badge>
                    </TableCell>
                    <TableCell className="text-[11px] text-muted">
                      {c.last_used_at ? relativeTime(c.last_used_at) : "never"}
                    </TableCell>
                    <TableCell className="text-[11px] text-muted" title={utcStamp(c.created_at)}>
                      {relativeTime(c.created_at)}
                    </TableCell>
                    {canManage && (
                      <TableCell className="text-right">
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={revoke.isPending || status === "revoked"}
                          onClick={() => revoke.mutate(c.id)}
                        >
                          Revoke
                        </Button>
                      </TableCell>
                    )}
                  </TableRow>
                );
              })}
              {!credentials.isPending && rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={canManage ? 7 : 6} className="py-8 text-center text-[11.5px] text-muted">
                    {live ? "No credentials exist in this workspace." : "Waiting for an API session…"}
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
      {revoke.isError && (
        <p className="mt-2 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Revoke failed: {errorText(revoke.error)}
        </p>
      )}
    </div>
  );
}
