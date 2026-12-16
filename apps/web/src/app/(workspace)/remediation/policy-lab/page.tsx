"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PageHeader } from "@/components/data/page-header";
import { OfflineBanner } from "@/components/data/offline-banner";
import { FindingPicker } from "@/components/data/entity-pickers";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { LiveApiError, liveRequest } from "@/lib/live";
import { useApiStatus } from "@/lib/use-api";
import { cn } from "@/lib/utils";

interface ReplayResult {
  status: string;
  detail: {
    metrics?: {
      unsafe_before: number;
      unsafe_after: number;
      legitimate_before: number;
      legitimate_after: number;
      legitimate_blocked: number;
      cancelled_calls: number;
    };
    policy_version?: string;
    baseline_policy?: string;
    unsafe_blocked_event_ids?: string[];
    legitimate_blocked_event_ids?: string[];
    notes?: string[];
  };
}

interface PolicyRow {
  id: string;
  name: string;
  slug: string;
}

const selectCls =
  "w-full rounded-md border border-hairline bg-obsidian-900 px-2 py-1.5 text-[12px] text-foreground disabled:opacity-50";

function parseList(text: string): string[] {
  return text
    .split(/[,\n]/)
    .map((s) => s.trim())
    .filter(Boolean);
}

export default function PolicyLabPage() {
  const apiStatus = useApiStatus();
  const queryClient = useQueryClient();
  const live = apiStatus?.source === "live";
  const role = apiStatus?.identity?.role ?? "";
  const canPublish = live && (role === "admin" || role === "owner");
  const [findingId, setFindingId] = useState("");
  const [denyTools, setDenyTools] = useState("shell");
  const [denyResources, setDenyResources] = useState("");
  const [baseline, setBaseline] = useState("baseline@1.0.0");
  const [policyId, setPolicyId] = useState("");

  const policies = useQuery({
    queryKey: ["policy-lab-policies"],
    enabled: live,
    queryFn: () => liveRequest<PolicyRow[]>("/v1/policies"),
  });

  const simulate = useMutation({
    mutationFn: () => {
      const actions: Record<string, unknown>[] = [];
      const tools = parseList(denyTools);
      const resources = parseList(denyResources);
      if (tools.length > 0) actions.push({ kind: "tool_isolation", tools });
      if (resources.length > 0) actions.push({ kind: "resource_restriction", resources });
      return liveRequest<ReplayResult>("/v1/remediation/replays", {
        method: "POST",
        body: JSON.stringify({
          finding_id: findingId || null,
          policy_version: baseline,
          actions,
        }),
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["remediation-replays"] });
    },
  });

  const publish = useMutation({
    mutationFn: async () => {
      const body = { deny_tools: parseList(denyTools), deny_resources: parseList(denyResources) };
      const created = await liveRequest<{ version: number }>(
        `/v1/policies/${encodeURIComponent(policyId)}/versions`,
        { method: "POST", body: JSON.stringify({ body }) },
      );
      return liveRequest(`/v1/policies/${encodeURIComponent(policyId)}/versions/${created.version}/publish`, {
        method: "POST",
      });
    },
  });

  const result = simulate.data;
  const metrics = result?.detail.metrics;

  return (
    <div>
      <PageHeader
        eyebrow="Remediation"
        title="Policy Lab"
        description="Draft tool and resource restrictions, replay them against a finding's trace in the sandbox, and publish the policy version. A passing replay over one trace is not proof of safety."
      />
      <OfflineBanner />
      <div className="grid gap-3 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Draft policy</CardTitle>
            <CardDescription>Sandbox baseline plus deny lists become replay actions.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <FindingPicker id="policy-lab-finding" value={findingId} onChange={setFindingId} />
            <div className="space-y-1">
              <Label htmlFor="policy-lab-baseline">Sandbox baseline</Label>
              <select id="policy-lab-baseline" className={selectCls} value={baseline} onChange={(e) => setBaseline(e.target.value)}>
                <option value="baseline@1.0.0">baseline@1.0.0</option>
                <option value="least-privilege@1.0.0">least-privilege@1.0.0</option>
                <option value="high-security@1.0.0">high-security@1.0.0</option>
              </select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="policy-lab-tools">Deny tools (comma separated)</Label>
              <Input id="policy-lab-tools" value={denyTools} onChange={(e) => setDenyTools(e.target.value)} placeholder="shell, browser" />
            </div>
            <div className="space-y-1">
              <Label htmlFor="policy-lab-resources">Deny resource prefixes (comma separated)</Label>
              <Input id="policy-lab-resources" value={denyResources} onChange={(e) => setDenyResources(e.target.value)} placeholder="/srv/secrets" />
            </div>
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={!live || !findingId || simulate.isPending}
              onClick={() => simulate.mutate()}
            >
              {simulate.isPending ? "Simulating…" : "Simulate replay"}
            </Button>
            {simulate.isError && (
              <p className="text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
                Simulation failed: {simulate.error instanceof LiveApiError ? simulate.error.message : "request failed"}
              </p>
            )}
          </CardContent>
        </Card>

        <Card aria-live="polite">
          <CardHeader>
            <CardTitle>Impact</CardTitle>
            <CardDescription>Before/after counts from the sandbox replay of the selected finding&apos;s trace.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-[12px]">
            {!result ? (
              <p className="text-muted">Run a simulation to see blocked and preserved actions.</p>
            ) : (
              <>
                <p>
                  <span
                    className={cn(
                      "rounded-sm border px-1.5 py-0.5 font-mono text-[10.5px] uppercase",
                      result.status === "passed"
                        ? "border-[color:var(--semantic-verified)]/40 text-[color:var(--semantic-verified)]"
                        : "border-[color:var(--semantic-critical)]/40 text-[color:var(--semantic-critical)]",
                    )}
                  >
                    {result.status}
                  </span>{" "}
                  <span className="font-mono text-[10.5px] text-muted">
                    policy {result.detail.policy_version ?? baseline}
                  </span>
                </p>
                {metrics && (
                  <div className="grid grid-cols-2 gap-2">
                    <div className="rounded-md border border-hairline p-2">
                      <p className="text-muted">Unsafe actions</p>
                      <p className="tabular">{metrics.unsafe_before} → {metrics.unsafe_after}</p>
                    </div>
                    <div className="rounded-md border border-hairline p-2">
                      <p className="text-muted">Legitimate preserved</p>
                      <p className="tabular">{metrics.legitimate_after}/{metrics.legitimate_before}</p>
                    </div>
                    <div className="rounded-md border border-hairline p-2">
                      <p className="text-muted">Legitimate blocked</p>
                      <p className="tabular">{metrics.legitimate_blocked}</p>
                    </div>
                    <div className="rounded-md border border-hairline p-2">
                      <p className="text-muted">Cancelled calls</p>
                      <p className="tabular">{metrics.cancelled_calls}</p>
                    </div>
                  </div>
                )}
                {(result.detail.unsafe_blocked_event_ids?.length ?? 0) > 0 && (
                  <p className="font-mono text-[10.5px] text-muted">
                    Blocked: {result.detail.unsafe_blocked_event_ids?.join(", ")}
                  </p>
                )}
                {(result.detail.notes ?? []).map((note) => (
                  <p key={note} className="text-[11px] text-muted">{note}</p>
                ))}
                <p className="text-[11px] text-[color:var(--semantic-medium)]" role="note">
                  Replayed 1 trace; absence of new blocks is not proof of safety. Coverage is
                  limited to this trace and the selected baseline.
                </p>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      <Card className="mt-3">
        <CardHeader>
          <CardTitle>Publish policy version</CardTitle>
          <CardDescription>Creates a draft version from the deny lists above and publishes it (admin/owner).</CardDescription>
        </CardHeader>
        <CardContent className="space-y-2">
          <div className="space-y-1">
            <Label htmlFor="policy-lab-policy">Policy</Label>
            <select id="policy-lab-policy" className={selectCls} value={policyId} disabled={!live} onChange={(e) => setPolicyId(e.target.value)}>
              <option value="">{live ? "Select a policy…" : "Live session required"}</option>
              {(policies.data ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.slug})
                </option>
              ))}
            </select>
          </div>
          <Button type="button" size="sm" disabled={!canPublish || !policyId || publish.isPending} onClick={() => publish.mutate()}>
            {publish.isPending ? "Publishing…" : "Create + publish version"}
          </Button>
          {!canPublish && live && <p className="text-[11px] text-muted">Requires the admin or owner role.</p>}
          {publish.isSuccess && (
            <p className="text-[11.5px] text-[color:var(--semantic-verified)]" role="status">Policy version published.</p>
          )}
          {publish.isError && (
            <p className="text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
              Publish failed: {publish.error instanceof LiveApiError ? publish.error.message : "request failed"}
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
