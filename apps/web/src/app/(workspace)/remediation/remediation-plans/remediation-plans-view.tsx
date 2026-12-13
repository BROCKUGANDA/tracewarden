"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { OfflineBanner } from "@/components/data/offline-banner";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { StatusDot } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Label, Textarea } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { relativeTime, utcStamp } from "@/lib/utils";

/** GET/POST /v1/remediation/plans (accepts ?status=). */
interface RemediationPlan {
  id: string;
  created_at: string;
  updated_at: string;
  finding_id: string | null;
  incident_id: string | null;
  title: string;
  status: string;
  priority: number;
  steps: unknown[];
  detail: Record<string, unknown>;
  owner_user_id: string | null;
  due_at: string | null;
  completed_at: string | null;
}

const PLAN_STATUSES = ["proposed", "approved", "executing", "blocked", "done"] as const;
type PlanStatus = (typeof PLAN_STATUSES)[number];
const ALL = "all";

function isPlanStatus(value: string): value is PlanStatus {
  return (PLAN_STATUSES as readonly string[]).includes(value);
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

function parseDetail(text: string): Record<string, unknown> {
  if (text.trim() === "") return {};
  const parsed: unknown = JSON.parse(text);
  if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("Detail must be a JSON object.");
  }
  return parsed as Record<string, unknown>;
}

export function RemediationPlansView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const queryClient = useQueryClient();

  const [statusFilter, setStatusFilter] = useState<string>(ALL);
  const [title, setTitle] = useState("");
  const [findingId, setFindingId] = useState("");
  const [incidentId, setIncidentId] = useState("");
  const [status, setStatus] = useState<PlanStatus>("proposed");
  const [detailText, setDetailText] = useState("{}");

  const plans = useQuery({
    queryKey: ["remediation-plans", apiStatus?.mode, statusFilter],
    enabled: live,
    queryFn: () =>
      liveRequest<RemediationPlan[]>(
        statusFilter === ALL
          ? "/v1/remediation/plans"
          : `/v1/remediation/plans?status=${encodeURIComponent(statusFilter)}`,
      ),
  });

  const create = useMutation({
    mutationFn: () =>
      liveRequest<RemediationPlan>("/v1/remediation/plans", {
        method: "POST",
        body: JSON.stringify({
          title: title.trim(),
          finding_id: findingId.trim() === "" ? null : findingId.trim(),
          incident_id: incidentId.trim() === "" ? null : incidentId.trim(),
          status,
          detail: parseDetail(detailText),
        }),
      }),
    onSuccess: async () => {
      setTitle("");
      setFindingId("");
      setIncidentId("");
      setStatus("proposed");
      setDetailText("{}");
      await queryClient.invalidateQueries({ queryKey: ["remediation-plans"] });
    },
  });

  const rows = plans.data ?? [];
  const canCreate = live && title.trim().length > 0;

  return (
    <div>
      <OfflineBanner />
      <div className="mb-3 flex flex-wrap items-center gap-3 text-[11px] text-muted">
        <span>{rows.length} plans</span>
        <SourceLabel source={metricSource(apiStatus, "/api/v1/remediation/plans")} />
      </div>

      {plans.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Remediation plans could not be loaded: {errorText(plans.error)}
        </p>
      )}

      <Card className="mb-4">
        <CardHeader>
          <div>
            <CardTitle>Create a plan</CardTitle>
            <CardDescription>Fixes for a finding or incident, tracked from proposal through execution.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <Label htmlFor="plan-title">Title</Label>
              <Input
                id="plan-title"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Rotate exposed validator key"
                maxLength={256}
              />
            </div>
            <div>
              <Label htmlFor="plan-status">Status</Label>
              <Select value={status} onValueChange={(value) => isPlanStatus(value) && setStatus(value)}>
                <SelectTrigger id="plan-status" aria-label="Plan status">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {PLAN_STATUSES.map((value) => (
                    <SelectItem key={value} value={value}>
                      {value}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label htmlFor="plan-finding">Finding ID (optional)</Label>
              <Input
                id="plan-finding"
                value={findingId}
                onChange={(e) => setFindingId(e.target.value)}
                placeholder="finding UUID"
              />
            </div>
            <div>
              <Label htmlFor="plan-incident">Incident ID (optional)</Label>
              <Input
                id="plan-incident"
                value={incidentId}
                onChange={(e) => setIncidentId(e.target.value)}
                placeholder="incident UUID"
              />
            </div>
          </div>
          <div>
            <Label htmlFor="plan-detail">Detail JSON</Label>
            <Textarea
              id="plan-detail"
              value={detailText}
              onChange={(e) => setDetailText(e.target.value)}
              className="font-mono text-[11.5px]"
              spellCheck={false}
            />
          </div>
          <Button
            variant="primary"
            disabled={!canCreate || create.isPending}
            onClick={() => create.mutate()}
          >
            {create.isPending ? "Creating…" : "Create plan"}
          </Button>
          {create.isError && (
            <p className="text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
              Create failed: {errorText(create.error)}
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Plans · {rows.length}</CardTitle>
          <div className="w-[160px]">
            <Select value={statusFilter} onValueChange={setStatusFilter}>
              <SelectTrigger aria-label="Filter plans by status">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL}>All statuses</SelectItem>
                {PLAN_STATUSES.map((value) => (
                  <SelectItem key={value} value={value}>
                    {value}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Title</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Priority</TableHead>
                <TableHead>Finding</TableHead>
                <TableHead>Incident</TableHead>
                <TableHead>Detail</TableHead>
                <TableHead>Created</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((plan) => (
                <TableRow key={plan.id}>
                  <TableCell className="max-w-[280px] font-medium">{plan.title}</TableCell>
                  <TableCell>
                    {isPlanStatus(plan.status) ? (
                      <StatusDot status={plan.status} />
                    ) : (
                      <span className="text-[12px]">{plan.status}</span>
                    )}
                  </TableCell>
                  <TableCell className="tabular">{plan.priority}</TableCell>
                  <TableCell className="font-mono text-[10.5px] text-muted">{plan.finding_id ?? "—"}</TableCell>
                  <TableCell className="font-mono text-[10.5px] text-muted">{plan.incident_id ?? "—"}</TableCell>
                  <TableCell className="max-w-[240px] truncate font-mono text-[10.5px] text-muted" title={JSON.stringify(plan.detail)}>
                    {JSON.stringify(plan.detail)}
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-[10.5px] text-muted" title={utcStamp(plan.created_at)}>
                    {relativeTime(plan.created_at)}
                  </TableCell>
                </TableRow>
              ))}
              {rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={7} className="py-8 text-center text-[11.5px] text-muted" role="status">
                    {!live
                      ? "Waiting for an API session…"
                      : plans.isPending
                        ? "Loading plans…"
                        : statusFilter === ALL
                          ? "No remediation plans yet. Create one above."
                          : `No plans with status “${statusFilter}”.`}
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
