"use client";

import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { validateTrace } from "@tracewarden/shared-types";
import type { Trace } from "@tracewarden/shared-types";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { SeverityBadge, VerificationBadge } from "@/components/ui/badge";
import { ExecutionTimeline } from "@/components/trace/execution-timeline";
import { AgentExecutionGraph } from "@/components/trace/agent-graph";
import { buildTimeline } from "@/components/trace/trace-utils";
import { SourceLabel } from "@/components/data/source-label";
import { DEMO_FINDINGS, EVIDENCE_ITEMS, MINER_ASSESSMENTS, VALIDATOR_VERIFICATION, demoTrace, toolInvocations, OBSERVATION_WINDOW } from "@/lib/api";
import { liveRequest } from "@/lib/live";
import { useTraceFilters } from "@/stores/trace";

interface LiveFinding {
  id: string;
  finding_ref: string;
  category: string;
  severity: "critical" | "high" | "medium" | "low" | "info";
  confidence: number;
  verification_status: "pending" | "verified" | "partially_verified" | "unsupported" | "contradicted";
  summary: string;
}

interface LiveFindingDetail extends LiveFinding {
  evidence: { id: string; event_id: string; relationship: string; supporting: boolean; resolved: boolean }[];
}

interface LiveEvaluation {
  id: string;
  miner_hotkey: string | null;
  miner_display_name: string | null;
  evidence_score: number;
  composite: number;
  details: Record<string, unknown>;
}

interface LivePage<T> {
  items: T[];
  total: number;
}

export function TraceWorkspace({ trace, suspiciousIds, isDemo, traceRecordId }: {
  trace: Trace;
  suspiciousIds: readonly string[];
  isDemo: boolean;
  /** Database record id for live sessions; enables API-backed panels. */
  traceRecordId?: string | undefined;
}) {
  const query = useTraceFilters((s) => s.query);
  const setQuery = useTraceFilters((s) => s.setQuery);
  const selectedId = useTraceFilters((s) => s.selectedEventId);
  const selectEvent = useTraceFilters((s) => s.selectEvent);
  const [tab, setTab] = useState("timeline");

  const rows = useMemo(() => buildTimeline(trace, suspiciousIds), [trace, suspiciousIds]);
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((r) => `${r.event.action} ${r.event.actor} ${r.event.tool ?? ""} ${r.event.event_id} ${r.event.resource ?? ""}`.toLowerCase().includes(q));
  }, [rows, query]);

  const validation = useMemo(() => validateTrace(trace), [trace]);
  const tools = useMemo(() => toolInvocations(trace), [trace]);
  const selectedRow = rows.find((r) => r.event.event_id === selectedId) ?? null;
  const hasDemoAnalysis = isDemo && trace.trace_id === demoTrace.trace_id;
  const evidenceForSelected = hasDemoAnalysis && selectedId
    ? EVIDENCE_ITEMS.filter((e) => e.eventId === selectedId)
    : [];

  const liveEnabled = !isDemo && Boolean(traceRecordId);
  const liveFindings = useQuery({
    queryKey: ["trace-findings", traceRecordId],
    enabled: liveEnabled,
    queryFn: () =>
      liveRequest<LivePage<LiveFinding>>(
        `/v1/findings?trace_record_id=${encodeURIComponent(traceRecordId as string)}&limit=50`,
      ),
  });
  const liveFindingDetails = useQuery({
    queryKey: ["trace-finding-details", traceRecordId, liveFindings.data?.items.map((f) => f.id).join(",")],
    enabled: liveEnabled && Boolean(liveFindings.data?.items.length),
    queryFn: async () => {
      const details = await Promise.all(
        (liveFindings.data?.items ?? []).map((f) =>
          liveRequest<LiveFindingDetail>(`/v1/findings/${encodeURIComponent(f.id)}`),
        ),
      );
      return details;
    },
  });
  const liveEvaluations = useQuery({
    queryKey: ["trace-evaluations", traceRecordId],
    enabled: liveEnabled,
    queryFn: () =>
      liveRequest<LivePage<LiveEvaluation>>(
        `/v1/evaluations?trace_record_id=${encodeURIComponent(traceRecordId as string)}&limit=50`,
      ),
  });
  const liveEvidenceForSelected = useMemo(() => {
    if (!selectedId || !liveFindingDetails.data) return [];
    return liveFindingDetails.data.flatMap((finding) =>
      finding.evidence
        .filter((ev) => ev.event_id === selectedId)
        .map((ev) => ({ finding, ev })),
    );
  }, [liveFindingDetails.data, selectedId]);
  const liveStatusCounts = useMemo(() => {
    const counts = { verified: 0, contradicted: 0, unsupported: 0, partially_verified: 0 };
    for (const f of liveFindings.data?.items ?? []) {
      if (f.verification_status === "verified") counts.verified += 1;
      else if (f.verification_status === "contradicted") counts.contradicted += 1;
      else if (f.verification_status === "unsupported") counts.unsupported += 1;
      else if (f.verification_status === "partially_verified") counts.partially_verified += 1;
    }
    return counts;
  }, [liveFindings.data]);

  useEffect(() => {
    selectEvent(null);
    setQuery("");
    setTab("timeline");
  }, [trace.trace_id, selectEvent, setQuery]);

  return (
    <div className="grid gap-3 xl:grid-cols-[minmax(0,1fr)_360px]">
      <div className="min-w-0 space-y-3">
        <Card>
          <CardHeader className="items-center">
            <div className="min-w-0">
              <CardTitle className="font-mono text-[13px]">{trace.trace_id}</CardTitle>
              <CardDescription>
                {trace.source_system} · schema {trace.schema_version} · {trace.events.length} events
              </CardDescription>
            </div>
            <span className={validation.ok ? "text-[11px] text-[color:var(--semantic-verified)]" : "text-[11px] text-[color:var(--semantic-critical)]"} role="status">
              {validation.ok ? "structure valid" : `${validation.issues.length} issue${validation.issues.length === 1 ? "" : "s"}`}
            </span>
          </CardHeader>
          <CardContent className="flex flex-wrap items-center gap-2 py-2.5">
            <div className="relative min-w-[220px] flex-1">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted" aria-hidden />
              <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Filter events by action, actor, tool, id…" aria-label="Filter events" className="pl-8" />
            </div>
            <span className="rounded-sm border border-hairline px-1.5 py-0.5 font-mono text-[10.5px] text-muted">
              {filtered.length}/{rows.length} shown
            </span>
            {isDemo && <span className="rounded-sm border border-[color:var(--semantic-medium)]/40 px-1.5 py-0.5 text-[10.5px] text-[color:var(--semantic-medium)]">demo fixture</span>}
            {liveEnabled && (
              <a
                href={`/investigate/assistant?trace_record_id=${encodeURIComponent(traceRecordId as string)}`}
                className="rounded-sm border border-hairline px-1.5 py-0.5 text-[10.5px] text-signal hover:border-signal/60"
              >
                Ask about this trace
              </a>
            )}
          </CardContent>
        </Card>

        <Tabs value={tab} onValueChange={setTab}>
          <TabsList aria-label="Investigation views">
            <TabsTrigger value="timeline">Timeline</TabsTrigger>
            <TabsTrigger value="graph">Agent graph</TabsTrigger>
            <TabsTrigger value="tools">Tool map</TabsTrigger>
          </TabsList>

          <TabsContent value="timeline">
            <Card>
              <CardContent className="max-h-[640px] overflow-y-auto">
                <ExecutionTimeline rows={filtered} selectedId={selectedId} onSelect={(id) => selectEvent(id === selectedId ? null : id)} />
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="graph">
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Agent execution graph</CardTitle>
                  <CardDescription>Solid edges are observed parent links; dashed amber edges are inferred.</CardDescription>
                </div>
              </CardHeader>
              <CardContent>
                <AgentExecutionGraph trace={trace} suspiciousIds={suspiciousIds} selectedEventId={selectedId} onSelect={(id) => selectEvent(id)} />
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="tools">
            <Card>
              <CardContent className="p-0">
                <table className="w-full text-[12px]">
                  <caption className="sr-only">Tool invocations derived from this trace</caption>
                  <thead>
                    <tr className="border-b border-hairline text-[10.5px] uppercase tracking-wider text-muted">
                      <th scope="col" className="px-4 py-2 text-left">Tool</th>
                      <th scope="col" className="px-4 py-2 text-right">Calls</th>
                      <th scope="col" className="px-4 py-2 text-right">Succeeded</th>
                      <th scope="col" className="px-4 py-2 text-right">Denied</th>
                      <th scope="col" className="px-4 py-2 text-left">Events</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tools.map((t) => (
                      <tr key={t.tool} className="border-b border-hairline last:border-0">
                        <td className="px-4 py-2 font-mono">{t.tool}</td>
                        <td className="px-4 py-2 text-right tabular">{t.calls}</td>
                        <td className="px-4 py-2 text-right tabular text-[color:var(--semantic-verified)]">{t.succeeded}</td>
                        <td className="px-4 py-2 text-right tabular text-[color:var(--semantic-high)]">{t.denied}</td>
                        <td className="px-4 py-2 font-mono text-[10.5px] text-muted">{t.eventIds.join(", ")}</td>
                      </tr>
                    ))}
                    {tools.length === 0 && (
                      <tr>
                        <td colSpan={5} className="px-4 py-6 text-center text-muted">No tool invocations in this trace.</td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      </div>

      <aside className="space-y-3" aria-label="Inspection panels">
        <Card>
          <CardHeader>
            <CardTitle>Evidence inspection</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-[11.5px]">
            {liveEnabled ? (
              liveFindings.isPending || ((liveFindings.data?.items.length ?? 0) > 0 && liveFindingDetails.isPending) ? (
                <p className="text-muted">Loading evidence…</p>
              ) : liveFindings.isError || liveFindingDetails.isError ? (
                <p className="text-[color:var(--semantic-high)]" role="alert">Evidence is unavailable from the API.</p>
              ) : !selectedRow ? (
                <p className="text-muted">Select an event to inspect its evidence.</p>
              ) : liveEvidenceForSelected.length > 0 ? (
                liveEvidenceForSelected.map(({ finding, ev }) => (
                  <div key={`${finding.id}:${ev.id}`} className="rounded-md border border-hairline p-2">
                    <p className="flex items-center justify-between font-mono text-[10.5px] text-muted">
                      {finding.finding_ref} · {ev.relationship}
                      <span className={ev.supporting ? "text-[color:var(--semantic-verified)]" : "text-[color:var(--semantic-medium)]"}>{ev.supporting ? "supporting" : "context"}</span>
                    </p>
                    <p className="mt-1">{finding.summary}</p>
                    <p className="mt-1 font-mono text-[10px] text-muted">{ev.resolved ? "reference resolves to a trace event" : "reference does not resolve"}</p>
                  </div>
                ))
              ) : (
                <p className="text-muted">No evidence is attached to {selectedRow.event.event_id} by any finding on this trace.</p>
              )
            ) : !hasDemoAnalysis ? (
              <p className="text-muted">{isDemo ? "No evidence fixture exists for this demo trace." : "Evidence records are not included in the live trace API response."}</p>
            ) : selectedRow ? (
              evidenceForSelected.length > 0 ? (
                evidenceForSelected.map((ev) => (
                  <div key={ev.id} className="rounded-md border border-hairline p-2">
                    <p className="flex items-center justify-between font-mono text-[10.5px] text-muted">
                      {ev.id} · {ev.classification}
                      <span className={ev.supporting ? "text-[color:var(--semantic-verified)]" : "text-[color:var(--semantic-medium)]"}>{ev.supporting ? "supporting" : "context"}</span>
                    </p>
                    <p className="mt-1">{ev.summary}</p>
                    <p className="mt-1 font-mono text-[10px] text-muted">sha256 {ev.sha256}</p>
                  </div>
                ))
              ) : (
                <p className="text-muted">No evidence is attached to {selectedRow.event.event_id}. Evidence exists for {EVIDENCE_ITEMS.length} events in this trace.</p>
              )
            ) : (
              <p className="text-muted">Select an event to inspect its evidence.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Findings</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {liveEnabled ? (
              liveFindings.isPending ? (
                <p className="text-[11.5px] text-muted">Loading findings…</p>
              ) : liveFindings.isError ? (
                <p className="text-[11.5px] text-[color:var(--semantic-high)]" role="alert">Findings are unavailable from the API.</p>
              ) : (liveFindings.data?.items.length ?? 0) === 0 ? (
                <p className="text-[11.5px] text-muted">No findings recorded for this trace.</p>
              ) : (
                liveFindings.data?.items.map((f) => (
                  <div key={f.id} className="rounded-md border border-hairline p-2 text-[11.5px]">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[10.5px] text-muted">{f.finding_ref}</span>
                      <SeverityBadge severity={f.severity} />
                    </div>
                    <p className="mt-1">{f.summary}</p>
                    <div className="mt-1 flex items-center justify-between text-[10.5px] text-muted">
                      <span>{f.category.replace(/_/g, " ")} · conf {(f.confidence * 100).toFixed(0)}%</span>
                      <VerificationBadge status={f.verification_status} />
                    </div>
                  </div>
                ))
              )
            ) : hasDemoAnalysis ? (
              DEMO_FINDINGS.map((f) => (
                <div key={f.finding_id} className="rounded-md border border-hairline p-2 text-[11.5px]">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[10.5px] text-muted">{f.finding_id}</span>
                    <SeverityBadge severity={f.severity} />
                  </div>
                  <p className="mt-1">{f.summary}</p>
                  <div className="mt-1 flex items-center justify-between text-[10.5px] text-muted">
                    <span>{f.category.replace(/_/g, " ")} · conf {(f.confidence * 100).toFixed(0)}%</span>
                    <VerificationBadge status={f.verification_status} />
                  </div>
                </div>
              ))
            ) : (
              <p className="text-[11.5px] text-muted">The live trace API does not return finding records for this trace.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Miner assessment comparison</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {liveEnabled ? (
              liveEvaluations.isPending ? (
                <p className="text-[11.5px] text-muted">Loading evaluations…</p>
              ) : liveEvaluations.isError ? (
                <p className="text-[11.5px] text-[color:var(--semantic-high)]" role="alert">Evaluations are unavailable from the API.</p>
              ) : (liveEvaluations.data?.items.length ?? 0) === 0 ? (
                <p className="text-[11.5px] text-muted">No miner evaluations recorded for this trace.</p>
              ) : (
                liveEvaluations.data?.items.map((e) => (
                  <div key={e.id} className="rounded-md border border-hairline p-2 text-[11.5px]">
                    <div className="flex items-center justify-between">
                      <span className="font-medium">{e.miner_display_name ?? e.miner_hotkey ?? "Unknown miner"}</span>
                      <span className="text-muted">{String(e.details.scoring_mode ?? "evidence_only")}</span>
                    </div>
                    <div className="mt-1 grid grid-cols-2 gap-1 text-center text-[10.5px] text-muted">
                      <span>evidence {(e.evidence_score * 100).toFixed(0)}%</span>
                      <span>composite {(e.composite * 100).toFixed(0)}%</span>
                    </div>
                  </div>
                ))
              )
            ) : hasDemoAnalysis ? (
              <>
                {MINER_ASSESSMENTS.map((m) => (
                  <div key={m.minerHotkey} className="rounded-md border border-hairline p-2 text-[11.5px]">
                    <div className="flex items-center justify-between">
                      <span className="font-medium">{m.minerName}</span>
                      <span className="capitalize text-muted">{m.verdict}</span>
                    </div>
                    <div className="mt-1 grid grid-cols-3 gap-1 text-center text-[10.5px] text-muted">
                      <span>conf {(m.confidence * 100).toFixed(0)}%</span>
                      <span>{m.findings} findings</span>
                      <span>{m.latencyMs} ms</span>
                    </div>
                    <p className="mt-1 text-[10.5px] text-muted">{m.note}</p>
                  </div>
                ))}
                <SourceLabel source={{ label: "miner-assessment (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
              </>
            ) : (
              <p className="text-[11.5px] text-muted">Miner assessments are not available from the live trace API.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Validator verification</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5 text-[11.5px]">
            {liveEnabled ? (
              liveFindings.isPending ? (
                <p className="text-muted">Loading verification…</p>
              ) : liveFindings.isError ? (
                <p className="text-[color:var(--semantic-high)]" role="alert">Verification is unavailable from the API.</p>
              ) : (
                <>
                  <div className="flex items-center justify-between">
                    <span className="text-muted">Verified</span>
                    <span className="tabular">{liveStatusCounts.verified}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-muted">Partially verified</span>
                    <span className="tabular">{liveStatusCounts.partially_verified}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-muted">Contradicted</span>
                    <span className="tabular">{liveStatusCounts.contradicted}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-muted">Unsupported</span>
                    <span className="tabular">{liveStatusCounts.unsupported}</span>
                  </div>
                  <p className="text-[10.5px] text-muted">Counts derived from live finding verification statuses for this trace.</p>
                </>
              )
            ) : hasDemoAnalysis ? (
              <>
                <div className="flex items-center justify-between">
                  <span className="text-muted">Validator</span>
                  <span>{VALIDATOR_VERIFICATION.validator}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted">Overall</span>
                  <VerificationBadge status={VALIDATOR_VERIFICATION.overall} />
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted">Verified / contradicted / unsupported</span>
                  <span className="tabular">
                    {VALIDATOR_VERIFICATION.verifiedFindings} / {VALIDATOR_VERIFICATION.contradictedFindings} / {VALIDATOR_VERIFICATION.unsupportedFindings}
                  </span>
                </div>
                <p className="text-[10.5px] text-muted">{VALIDATOR_VERIFICATION.note}</p>
              </>
            ) : (
              <p className="text-[11.5px] text-muted">Validator verification is not available from the live trace API.</p>
            )}
          </CardContent>
        </Card>
      </aside>
    </div>
  );
}
