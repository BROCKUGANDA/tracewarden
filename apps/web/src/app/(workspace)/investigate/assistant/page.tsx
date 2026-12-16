"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useMutation } from "@tanstack/react-query";
import { PageHeader } from "@/components/data/page-header";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { LiveApiError, liveRequest } from "@/lib/live";
import { useApiStatus } from "@/lib/use-api";
import { cn } from "@/lib/utils";

interface Citation {
  kind: string;
  id: string;
  label: string;
}

interface AssistantResult {
  answer: string;
  citations: Citation[];
  confidence_state: string;
  tool_calls: { tool: string; result_count: number }[];
  model: string;
}

const CITATION_HREFS: Record<string, string> = {
  trace: "/investigate/trace-explorer",
  finding: "/investigate/evidence-vault",
  evidence: "/investigate/evidence-vault",
  evaluation: "/research/evaluation-history",
  policy: "/remediation/policy-library",
  agent: "/organization/agents",
};

const STATE_TONES: Record<string, string> = {
  observed: "border-[color:var(--semantic-verified)]/40 text-[color:var(--semantic-verified)]",
  inferred: "border-[color:var(--semantic-medium)]/40 text-[color:var(--semantic-medium)]",
  hypothesis: "border-intelligence/40 text-intelligence",
  insufficient_evidence:
    "border-[color:var(--semantic-critical)]/40 text-[color:var(--semantic-critical)]",
};

export default function AssistantPage() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const [question, setQuestion] = useState("What happened in this trace? Which findings were recorded?");
  const [traceRecordId, setTraceRecordId] = useState("");
  const [findingId, setFindingId] = useState("");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const trace = params.get("trace_record_id");
    const finding = params.get("finding_id");
    if (trace) setTraceRecordId(trace);
    if (finding) setFindingId(finding);
  }, []);

  const mutation = useMutation({
    mutationFn: () =>
      liveRequest<AssistantResult>("/v1/assistant/query", {
        method: "POST",
        body: JSON.stringify({
          question,
          context: {
            trace_record_id: traceRecordId.trim() || null,
            finding_id: findingId.trim() || null,
          },
        }),
      }),
  });
  const result = mutation.data;

  return (
    <div>
      <PageHeader
        eyebrow="Investigate"
        title="Warden Assistant"
        description="Contextual questions answered only from records in this workspace, with citations to the underlying evidence. The assistant is read-only."
      />
      <OfflineBanner />
      <Card className="mb-4">
        <CardHeader>
          <CardTitle>Ask</CardTitle>
          <CardDescription>
            Answers cite trace, finding, evidence, evaluation, policy, or agent records retrieved
            by tenant-scoped tools. Uncited or unsupported answers are reported as insufficient
            evidence.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {!live ? (
            <p className="text-[12px] text-muted">
              A live API session is required to query the assistant.
            </p>
          ) : (
            <>
              <div className="space-y-1">
                <Label htmlFor="assistant-question">Question</Label>
                <textarea
                  id="assistant-question"
                  className="w-full rounded-md border border-hairline bg-obsidian-900 px-2.5 py-1.5 text-[12px] text-foreground"
                  rows={3}
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                />
              </div>
              <div className="grid gap-2 sm:grid-cols-2">
                <div className="space-y-1">
                  <Label htmlFor="assistant-trace">Trace record ID (optional)</Label>
                  <Input id="assistant-trace" value={traceRecordId} onChange={(e) => setTraceRecordId(e.target.value)} placeholder="Paste a trace record ID" />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="assistant-finding">Finding ID (optional)</Label>
                  <Input id="assistant-finding" value={findingId} onChange={(e) => setFindingId(e.target.value)} placeholder="Paste a finding ID" />
                </div>
              </div>
              <Button
                type="button"
                variant="primary"
                size="sm"
                disabled={!question.trim() || mutation.isPending}
                onClick={() => mutation.mutate()}
              >
                {mutation.isPending ? "Asking…" : "Ask"}
              </Button>
              {mutation.isError && (
                <p className="text-[12px] text-[color:var(--semantic-critical)]" role="alert">
                  Assistant query failed:{" "}
                  {mutation.error instanceof LiveApiError ? mutation.error.message : "request failed"}
                </p>
              )}
            </>
          )}
        </CardContent>
      </Card>

      {result && (
        <Card aria-live="polite">
          <CardHeader>
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>Answer</CardTitle>
              <span
                className={cn(
                  "rounded-sm border px-1.5 py-0.5 font-mono text-[10.5px] uppercase tracking-wide",
                  STATE_TONES[result.confidence_state] ?? STATE_TONES.insufficient_evidence,
                )}
              >
                {result.confidence_state.replace(/_/g, " ")}
              </span>
              <span className="font-mono text-[10.5px] text-muted">model {result.model}</span>
            </div>
          </CardHeader>
          <CardContent className="space-y-3 text-[12px]">
            <p className="leading-relaxed">{result.answer}</p>
            {result.tool_calls.length > 0 && (
              <p className="text-[10.5px] text-muted">
                Tools: {result.tool_calls.map((c) => `${c.tool} (${c.result_count})`).join(" · ")}
              </p>
            )}
            {result.citations.length > 0 ? (
              <div>
                <p className="mb-1 font-medium">Citations</p>
                <ul className="space-y-1">
                  {result.citations.map((c) => (
                    <li key={`${c.kind}:${c.id}`}>
                      <Link
                        href={CITATION_HREFS[c.kind] ?? "/investigate/trace-explorer"}
                        className="font-mono text-[11px] text-signal hover:underline"
                      >
                        {c.kind} {c.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="text-muted">No supporting records were retrieved for this answer.</p>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
