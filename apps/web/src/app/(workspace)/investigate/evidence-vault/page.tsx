"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search, CheckCircle2, CircleSlash, XCircle } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Badge, SeverityBadge } from "@/components/ui/badge";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { utcStamp } from "@/lib/utils";
import { cn } from "@/lib/utils";
import type { Severity } from "@tracewarden/shared-types";

const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];

function toSeverity(value: string): Severity {
  return SEVERITIES.includes(value as Severity) ? (value as Severity) : "info";
}

interface Finding {
  id: string;
  created_at: string;
  finding_ref: string;
  trace_record_id: string;
  category: string;
  severity: string;
  confidence: number;
  verification_status: string;
  summary: string;
  policy_reference: string | null;
  recommended_action: string | null;
}

interface EvidenceRef {
  id: string;
  event_id: string;
  relationship: string;
  supporting: boolean;
  resolved: boolean;
}

interface FindingDetail extends Finding {
  evidence: EvidenceRef[];
}

interface FindingPage {
  items: Finding[];
  total: number;
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export default function EvidenceVaultPage() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<string | null>(null);

  const findings = useQuery({
    queryKey: ["findings", apiStatus?.mode, "evidence-vault"],
    enabled: live,
    queryFn: () => liveRequest<FindingPage>("/v1/findings?limit=100"),
  });

  const rows = findings.data?.items ?? [];
  const activeId = selected ?? rows[0]?.id ?? null;

  const detail = useQuery({
    queryKey: ["finding-detail", activeId],
    enabled: live && activeId !== null,
    queryFn: () => liveRequest<FindingDetail>(`/v1/findings/${encodeURIComponent(activeId as string)}`),
  });

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((f) =>
      `${f.finding_ref} ${f.category} ${f.summary} ${f.trace_record_id}`.toLowerCase().includes(q),
    );
  }, [rows, query]);

  const active = detail.data;

  return (
    <div>
      <PageHeader
        eyebrow="Investigate"
        title="Evidence Vault"
        description="Evidence references captured for each finding, with whether the reference supports the finding and whether it resolved against the trace."
      />
      <OfflineBanner />

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="relative min-w-[240px] max-w-md flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted" aria-hidden />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search findings by ref, category, trace…"
            aria-label="Search findings"
            className="pl-8"
          />
        </div>
        <SourceLabel source={metricSource(apiStatus, "/api/v1/findings")} />
      </div>

      {(findings.isError || detail.isError) && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          {findings.isError
            ? `Findings could not be loaded: ${errorText(findings.error)}`
            : `Finding detail could not be loaded: ${errorText(detail.error)}`}
        </p>
      )}

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="space-y-1.5" role="list" aria-label="Findings with evidence">
          {filtered.map((f) => (
            <button
              key={f.id}
              type="button"
              role="listitem"
              onClick={() => setSelected(f.id)}
              aria-pressed={f.id === activeId}
              className={cn(
                "w-full rounded-md border px-3 py-2 text-left",
                f.id === activeId ? "border-signal/40 bg-obsidian-800/60" : "border-hairline hover:bg-obsidian-800/40",
              )}
            >
              <div className="flex flex-wrap items-center gap-2 text-[12px]">
                <span className="font-mono text-[10.5px] text-muted">{f.finding_ref}</span>
                <SeverityBadge severity={toSeverity(f.severity)} />
                <Badge variant="outline">{f.verification_status}</Badge>
                <span className="ml-auto font-mono text-[10px] text-muted">{Math.round(f.confidence * 100)}%</span>
              </div>
              <p className="mt-0.5 text-[11px] text-muted">{f.summary}</p>
            </button>
          ))}
          {findings.isPending && <p className="py-8 text-center text-[12px] text-muted">Loading findings…</p>}
          {!findings.isPending && filtered.length === 0 && (
            <p className="py-8 text-center text-[12px] text-muted">
              {live ? (query ? `No finding matches “${query}”.` : "No findings exist in this workspace yet.") : "Waiting for an API session…"}
            </p>
          )}
        </div>

        <Card>
          <CardContent className="space-y-2 text-[12px]">
            {active ? (
              <>
                <p className="font-display text-[14px]">{active.finding_ref}</p>
                <p className="text-muted">{active.summary}</p>
                <dl className="space-y-1 border-t border-hairline pt-2 text-[11px]">
                  {[
                    ["category", active.category],
                    ["severity", active.severity],
                    ["verification", active.verification_status],
                    ["confidence", `${Math.round(active.confidence * 100)}%`],
                    ["trace", active.trace_record_id],
                    ["policy", active.policy_reference ?? "—"],
                    ["action", active.recommended_action ?? "—"],
                    ["created", utcStamp(active.created_at)],
                  ].map(([k, v]) => (
                    <div key={k} className="flex justify-between gap-3">
                      <dt className="text-muted">{k}</dt>
                      <dd className="truncate text-right font-mono" title={v}>{v}</dd>
                    </div>
                  ))}
                </dl>
                <p className="border-t border-hairline pt-2 text-[10.5px] uppercase tracking-wider text-muted">
                  Evidence · {active.evidence.length}
                </p>
                <ul className="space-y-1">
                  {active.evidence.map((e) => (
                    <li key={e.id} className="flex items-center gap-2 rounded border border-hairline px-2 py-1 text-[11px]">
                      {e.supporting ? (
                        <CheckCircle2 className="h-3 w-3 text-[color:var(--semantic-verified)]" aria-label="supporting" />
                      ) : (
                        <XCircle className="h-3 w-3 text-[color:var(--semantic-medium)]" aria-label="context" />
                      )}
                      {e.resolved ? (
                        <span className="text-[10px] text-[color:var(--semantic-verified)]">resolved</span>
                      ) : (
                        <CircleSlash className="h-3 w-3 text-[color:var(--semantic-critical)]" aria-label="unresolved" />
                      )}
                      <span className="truncate font-mono text-[10.5px] text-muted">{e.event_id}</span>
                      <span className="ml-auto truncate text-[10.5px]">{e.relationship}</span>
                    </li>
                  ))}
                  {active.evidence.length === 0 && <li className="text-[11px] text-muted">No evidence references recorded.</li>}
                </ul>
              </>
            ) : (
              <p className="text-muted">{detail.isPending && activeId ? "Loading evidence…" : "Select a finding."}</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
