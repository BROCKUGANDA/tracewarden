"use client";

import { useMemo, useState } from "react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent } from "@/components/ui/card";
import { SeverityBadge, StatusDot } from "@/components/ui/badge";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { type IncidentStatus } from "@/lib/api";
import { metricSource } from "@/lib/api-source";
import { useApiStatus, useIncidents } from "@/lib/use-api";
import { OfflineBanner } from "@/components/data/offline-banner";
import { relativeTime, shortKey } from "@/lib/utils";
import { ShieldCheck, ShieldAlert } from "lucide-react";

const STATUSES: (IncidentStatus | "all")[] = ["all", "open", "triage", "contained", "resolved"];

export default function IncidentsPage() {
  const [status, setStatus] = useState<IncidentStatus | "all">("all");
  const [severity, setSeverity] = useState<string>("all");
  const apiStatus = useApiStatus();
  const incidents = useIncidents(apiStatus);
  const rows = incidents.data?.items ?? [];

  const filtered = useMemo(
    () => rows.filter((i) => (status === "all" || i.status === status) && (severity === "all" || i.severity === severity)),
    [rows, status, severity],
  );

  return (
    <div>
      <PageHeader eyebrow="Investigate" title="Incidents" description="Security incidents opened from verified findings, with severity, status, owner and the affected miner." />
      <OfflineBanner />
      {incidents.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Incidents could not be loaded: {incidents.error instanceof Error ? incidents.error.message : "request failed"}
        </p>
      )}

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="w-40">
          <label htmlFor="inc-status" className="sr-only">
            Filter by status
          </label>
          <Select value={status} onValueChange={(v) => setStatus(v as IncidentStatus | "all")}>
            <SelectTrigger id="inc-status">
              <SelectValue placeholder="Status" />
            </SelectTrigger>
            <SelectContent>
              {STATUSES.map((s) => (
                <SelectItem key={s} value={s}>
                  {s === "all" ? "All statuses" : s}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="w-40">
          <label htmlFor="inc-sev" className="sr-only">
            Filter by severity
          </label>
          <Select value={severity} onValueChange={setSeverity}>
            <SelectTrigger id="inc-sev">
              <SelectValue placeholder="Severity" />
            </SelectTrigger>
            <SelectContent>
              {["all", "critical", "high", "medium", "low", "info"].map((s) => (
                <SelectItem key={s} value={s}>
                  {s === "all" ? "All severities" : s}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <span role="status" className="text-[11.5px] text-muted">
          {incidents.isPending ? "loading incidents…" : `${filtered.length} of ${rows.length} incidents`}
        </span>
        <div className="ml-auto">
          <SourceLabel source={metricSource(apiStatus, "/api/v1/incidents")} />
        </div>
      </div>

      <div className="grid gap-2">
        {filtered.map((i) => (
          <Card key={i.id}>
            <CardContent className="flex flex-wrap items-start gap-3 py-3">
              <span aria-hidden className={i.status === "resolved" ? "text-[color:var(--semantic-verified)]" : "text-[color:var(--semantic-critical)]"}>
                {i.status === "resolved" ? <ShieldCheck className="h-4 w-4" /> : <ShieldAlert className="h-4 w-4" />}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-[10.5px] text-muted">{i.id}</span>
                  <h3 className="font-display text-[13px]">{i.title}</h3>
                  <SeverityBadge severity={i.severity} />
                  <StatusDot status={i.status} />
                </div>
                <p className="mt-1 text-[11.5px] text-muted">{i.summary}</p>
                <p className="mt-1 text-[10.5px] text-muted">
                  {i.category.replace(/_/g, " ")} · owner {i.owner} · {i.evidenceCount} evidence · {relativeTime(i.openedAt)}
                  {i.affectedMiner ? ` · miner ${shortKey(i.affectedMiner, 6, 4)}` : ""}
                </p>
              </div>
            </CardContent>
          </Card>
        ))}
        {filtered.length === 0 && <p className="rounded-lg border border-dashed border-hairline py-10 text-center text-[12px] text-muted">No incidents match these filters.</p>}
      </div>
    </div>
  );
}
