"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent } from "@/components/ui/card";
import { SeverityBadge } from "@/components/ui/badge";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus, useIncidents, useTraces } from "@/lib/use-api";
import { relativeTime, utcStamp } from "@/lib/utils";
import { cn } from "@/lib/utils";
import { useSessionStore } from "@/stores/session";
import type { Severity } from "@tracewarden/shared-types";

type Kind =
  | "finding"
  | "incident"
  | "evaluation"
  | "registration"
  | "deregistration"
  | "weights"
  | "verification";

interface Entry {
  id: string;
  kind: Kind;
  message: string;
  severity?: Severity;
  actor: string;
  at: string;
}

interface Finding {
  id: string;
  created_at: string;
  finding_ref: string;
  category: string;
  severity: string;
  summary: string;
}

interface FindingPage {
  items: Finding[];
}

interface AuditRecord {
  id: string;
  created_at: string;
  actor_user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  outcome: string;
}

interface AuditPage {
  items: AuditRecord[];
}

const KINDS: (Kind | "all")[] = ["all", "finding", "incident", "evaluation", "registration", "deregistration", "weights", "verification"];

const KIND_COLOR: Record<Kind, string> = {
  finding: "bg-[color:var(--semantic-critical)]",
  incident: "bg-[color:var(--semantic-high)]",
  evaluation: "bg-intelligence",
  registration: "bg-[color:var(--semantic-verified)]",
  deregistration: "bg-[color:var(--semantic-neutral)]",
  weights: "bg-electric",
  verification: "bg-signal",
};

const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];

function auditKind(action: string): Kind {
  if (action.includes("weight")) return "weights";
  if (action.includes("delete") || action.includes("revoke") || action.includes("remove")) return "deregistration";
  if (action.includes("credential") || action.includes("membership") || action.includes("organization")) return "registration";
  if (action.includes("policy")) return "verification";
  return "verification";
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export default function ActivityFeedPage() {
  const [kind, setKind] = useState<Kind | "all">("all");
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const role = useSessionStore((s) => s.session?.role ?? "viewer");
  const canReadAudit = role === "owner" || role === "admin";

  const incidents = useIncidents(apiStatus);
  const traces = useTraces(apiStatus);
  const findings = useQuery({
    queryKey: ["findings", apiStatus?.mode, "activity-feed"],
    enabled: live,
    queryFn: () => liveRequest<FindingPage>("/v1/findings?limit=100"),
  });
  const audit = useQuery({
    queryKey: ["audit", apiStatus?.mode, "activity"],
    enabled: live && canReadAudit,
    queryFn: () => liveRequest<AuditPage>("/v1/audit?limit=100"),
  });

  const entries = useMemo<Entry[]>(() => {
    const out: Entry[] = [];
    for (const incident of incidents.data?.items ?? []) {
      out.push({
        id: `incident:${incident.id}`,
        kind: "incident",
        message: `Incident ${incident.id} · ${incident.title}`,
        severity: incident.severity,
        actor: incident.owner,
        at: incident.openedAt,
      });
    }
    for (const trace of traces.data?.items ?? []) {
      out.push({
        id: `trace:${trace.recordId ?? trace.traceId}`,
        kind: "evaluation",
        message: `Trace ${trace.traceId} submitted from ${trace.sourceSystem} (${trace.eventCount} events)`,
        actor: trace.sourceSystem,
        at: trace.submittedAt,
      });
    }
    for (const finding of findings.data?.items ?? []) {
      out.push({
        id: `finding:${finding.id}`,
        kind: "finding",
        message: `Finding ${finding.finding_ref} · ${finding.category} · ${finding.summary}`,
        severity: SEVERITIES.includes(finding.severity as Severity) ? (finding.severity as Severity) : "info",
        actor: "analysis",
        at: finding.created_at,
      });
    }
    for (const record of audit.data?.items ?? []) {
      out.push({
        id: `audit:${record.id}`,
        kind: auditKind(record.action),
        message: `${record.action} · ${record.resource_type}${record.resource_id ? `/${record.resource_id}` : ""} · ${record.outcome}`,
        actor: record.actor_user_id ?? "system",
        at: record.created_at,
      });
    }
    return out.sort((a, b) => Date.parse(b.at) - Date.parse(a.at)).slice(0, 200);
  }, [incidents.data, traces.data, findings.data, audit.data]);

  const items = entries.filter((e) => kind === "all" || e.kind === kind);
  const errors = [
    incidents.isError ? `Incidents: ${errorText(incidents.error)}` : null,
    traces.isError ? `Traces: ${errorText(traces.error)}` : null,
    findings.isError ? `Findings: ${errorText(findings.error)}` : null,
    audit.isError ? `Audit: ${errorText(audit.error)}` : null,
  ].filter(Boolean) as string[];

  return (
    <div>
      <PageHeader
        eyebrow="Overview"
        title="Activity Feed"
        description="Chronological stream of findings, incidents, trace submissions and audited actions in this workspace."
      />
      <OfflineBanner />

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="flex flex-wrap gap-1" role="group" aria-label="Filter activity by kind">
          {KINDS.map((k) => (
            <button
              key={k}
              type="button"
              onClick={() => setKind(k)}
              aria-pressed={kind === k}
              className={cn(
                "rounded-md border px-2 py-1 text-[11.5px] capitalize",
                kind === k ? "border-signal/50 bg-signal/10 text-signal" : "border-hairline text-secondary hover:border-signal/30",
              )}
            >
              {k}
            </button>
          ))}
        </div>
        <div className="ml-auto">
          <SourceLabel source={metricSource(apiStatus, "/api/v1/incidents,traces,findings,audit")} />
        </div>
      </div>

      {errors.map((error) => (
        <p key={error} className="mb-2 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          {error}
        </p>
      ))}
      {!canReadAudit && (
        <p className="mb-2 text-[11px] text-muted">
          Audited actions are visible to owner/admin roles only; this feed shows incidents, traces and findings.
        </p>
      )}

      <Card>
        <CardContent className="p-0">
          <ol className="divide-y divide-[color:var(--wc-border)]" aria-label="Activity entries">
            {items.map((a) => (
              <li key={a.id} className="flex items-start gap-3 px-4 py-3">
                <span aria-hidden className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full", KIND_COLOR[a.kind])} />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-sm border border-hairline px-1.5 text-[10px] uppercase tracking-wide text-muted">{a.kind}</span>
                    {a.severity && <SeverityBadge severity={a.severity} />}
                  </div>
                  <p className="mt-1 text-[12.5px]">{a.message}</p>
                  <p className="text-[10.5px] text-muted">
                    {a.actor} · <time dateTime={a.at}>{relativeTime(a.at)}</time> · {utcStamp(a.at)}
                  </p>
                </div>
              </li>
            ))}
            {items.length === 0 && (
              <li className="px-4 py-8 text-center text-[12px] text-muted">
                {live ? "No activity of this kind." : "Waiting for an API session…"}
              </li>
            )}
          </ol>
        </CardContent>
      </Card>
    </div>
  );
}
