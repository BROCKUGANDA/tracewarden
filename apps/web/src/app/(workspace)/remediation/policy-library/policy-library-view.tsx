"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { relativeTime } from "@/lib/utils";
import { useSessionStore } from "@/stores/session";

interface Policy {
  id: string;
  created_at: string;
  updated_at: string;
  name: string;
  slug: string;
  description: string;
  is_enabled: boolean;
  severity_floor: string;
  rules: Record<string, unknown>;
}

const SEVERITY_FLOORS = ["info", "low", "medium", "high", "critical"] as const;

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export function PolicyLibraryView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const role = useSessionStore((s) => s.session?.role ?? "viewer");
  const canManage = role === "owner" || role === "admin";
  const queryClient = useQueryClient();

  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [description, setDescription] = useState("");
  const [severityFloor, setSeverityFloor] = useState<(typeof SEVERITY_FLOORS)[number]>("low");
  const [rules, setRules] = useState("{}");
  const [formError, setFormError] = useState<string | null>(null);

  const policies = useQuery({
    queryKey: ["policies", apiStatus?.mode],
    enabled: live,
    queryFn: () => liveRequest<Policy[]>("/v1/policies"),
  });

  const create = useMutation({
    mutationFn: async () => {
      let parsedRules: unknown;
      try {
        parsedRules = JSON.parse(rules);
      } catch {
        throw new Error("Rules must be valid JSON.");
      }
      if (typeof parsedRules !== "object" || parsedRules === null || Array.isArray(parsedRules)) {
        throw new Error("Rules must be a JSON object.");
      }
      return liveRequest<Policy>("/v1/policies", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          slug: slug.trim(),
          description: description.trim(),
          severity_floor: severityFloor,
          rules: parsedRules,
        }),
      });
    },
    onSuccess: async (policy) => {
      setName("");
      setSlug("");
      setDescription("");
      setRules("{}");
      setFormError(null);
      await queryClient.invalidateQueries({ queryKey: ["policies"] });
      setDescription(`Created ${policy.slug}.`);
    },
    onError: (error) => setFormError(errorText(error)),
  });

  const remove = useMutation({
    mutationFn: (id: string) =>
      liveRequest<void>(`/v1/policies/${encodeURIComponent(id)}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["policies"] }),
  });

  const rows = policies.data ?? [];

  return (
    <div>
      <PageHeader
        eyebrow="Remediation"
        title="Policy Library"
        description="Versioned policies enforced by the tool gateway, agent runtime and remediation service. Each policy is scoped and auditable."
      />
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/policies")} />
      </div>

      {policies.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Policies could not be loaded: {errorText(policies.error)}
        </p>
      )}

      {canManage && (
        <Card className="mb-4">
          <CardHeader>
            <CardTitle>New policy</CardTitle>
            <CardDescription>Rules are stored as a JSON object and evaluated by the API.</CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="grid gap-2 sm:grid-cols-2"
              onSubmit={(event) => {
                event.preventDefault();
                setFormError(null);
                create.mutate();
              }}
            >
              <div>
                <label htmlFor="policy-name" className="text-[11px] font-medium text-secondary">Name</label>
                <Input id="policy-name" required value={name} onChange={(e) => setName(e.target.value)} />
              </div>
              <div>
                <label htmlFor="policy-slug" className="text-[11px] font-medium text-secondary">Slug</label>
                <Input id="policy-slug" required pattern="[a-z0-9][a-z0-9-]*" value={slug} onChange={(e) => setSlug(e.target.value)} />
              </div>
              <div className="sm:col-span-2">
                <label htmlFor="policy-description" className="text-[11px] font-medium text-secondary">Description</label>
                <Input id="policy-description" value={description} onChange={(e) => setDescription(e.target.value)} />
              </div>
              <div className="sm:col-span-2">
                <label htmlFor="policy-rules" className="text-[11px] font-medium text-secondary">Rules (JSON)</label>
                <textarea
                  id="policy-rules"
                  rows={3}
                  value={rules}
                  onChange={(e) => setRules(e.target.value)}
                  className="w-full rounded-md border border-hairline bg-obsidian-900/60 px-3 py-2 font-mono text-[11.5px] text-primary focus-visible:outline focus-visible:outline-1 focus-visible:outline-signal"
                />
              </div>
              <div className="w-40">
                <label htmlFor="policy-severity" className="text-[11px] font-medium text-secondary">Severity floor</label>
                <Select value={severityFloor} onValueChange={(v) => setSeverityFloor(v as typeof severityFloor)}>
                  <SelectTrigger id="policy-severity">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {SEVERITY_FLOORS.map((s) => (
                      <SelectItem key={s} value={s}>{s}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="flex items-end justify-end">
                <Button type="submit" variant="primary" disabled={create.isPending || !live || !name.trim() || !slug.trim()}>
                  {create.isPending ? "Creating…" : "Create policy"}
                </Button>
              </div>
            </form>
            {formError && (
              <p className="mt-2 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">{formError}</p>
            )}
          </CardContent>
        </Card>
      )}

      <div className="grid gap-3 lg:grid-cols-2">
        {rows.map((p) => (
          <Card key={p.id}>
            <CardHeader>
              <div>
                <CardTitle className="text-[14px]">{p.name}</CardTitle>
                <CardDescription>
                  <span className="font-mono">{p.slug}</span> · floor {p.severity_floor} · {Object.keys(p.rules).length} rule key{Object.keys(p.rules).length === 1 ? "" : "s"} · updated {relativeTime(p.updated_at)}
                </CardDescription>
              </div>
              <Badge>{p.is_enabled ? "enabled" : "disabled"}</Badge>
            </CardHeader>
            <CardContent className="space-y-2">
              <p className="text-[11.5px] text-muted">{p.description || "No description."}</p>
              {canManage && (
                <Button size="sm" variant="secondary" disabled={remove.isPending} onClick={() => remove.mutate(p.id)}>
                  Delete
                </Button>
              )}
            </CardContent>
          </Card>
        ))}
        {!policies.isPending && rows.length === 0 && (
          <Card>
            <CardContent className="py-8 text-center text-[12px] text-muted">
              {live ? "No policies exist in this workspace yet." : "Waiting for an API session…"}
            </CardContent>
          </Card>
        )}
      </div>
      {remove.isError && (
        <p className="mt-2 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Delete failed: {errorText(remove.error)}
        </p>
      )}
    </div>
  );
}
