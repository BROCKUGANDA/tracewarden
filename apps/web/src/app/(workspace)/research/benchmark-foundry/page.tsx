"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PageHeader } from "@/components/data/page-header";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LiveApiError, liveRequest } from "@/lib/live";
import { useApiStatus, useBenchmarks } from "@/lib/use-api";
import { utcStamp } from "@/lib/utils";
import { BenchmarkDatasetsView } from "./benchmark-datasets-view";

/** Foundry scenario catalog (mirrors services/benchmark-foundry SCENARIOS). */
const SCENARIO_IDS = [
  "prompt_injection",
  "tool_abuse",
  "data_leakage",
  "privilege_escalation",
  "cross_agent_manipulation",
  "unauthorized_resource_access",
  "malicious_tool_output",
  "policy_bypass",
  "false_positive_challenge",
  "multi_stage_agent_attack",
] as const;

interface EvaluationRow {
  id: string;
  miner_hotkey: string | null;
  miner_display_name: string | null;
  benchmark_version_id: string | null;
  composite: number;
  evidence_score: number;
  created_at: string;
}

function GeneratePanel() {
  const apiStatus = useApiStatus();
  const datasets = useBenchmarks(apiStatus);
  const queryClient = useQueryClient();
  const [datasetId, setDatasetId] = useState("");
  const [scenarioId, setScenarioId] = useState<string>(SCENARIO_IDS[0]);
  const [count, setCount] = useState(20);
  const [seed, setSeed] = useState(42);
  const live = apiStatus?.source === "live";
  const role = apiStatus?.identity?.role ?? "";
  const canGenerate = live && (role === "admin" || role === "owner");
  const rows = (datasets.data?.items ?? []).filter((d) => d.id);

  const mutation = useMutation({
    mutationFn: () =>
      liveRequest(`/v1/benchmarks/datasets/${encodeURIComponent(datasetId)}/generate`, {
        method: "POST",
        body: JSON.stringify({ scenario_id: scenarioId, count, seed }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["benchmarks"] });
    },
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>Generate dataset (foundry)</CardTitle>
        <CardDescription>
          Deterministic generation for a dataset version, written by the API from the benchmark
          foundry. Same scenario + seed produces identical artifacts.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-2 text-[11.5px]">
        {!canGenerate ? (
          <p className="text-muted">
            {live
              ? "Generating datasets requires the admin or owner role."
              : "Generation is available only with a live API session."}
          </p>
        ) : (
          <>
            <label className="block">
              <span className="text-muted">Dataset</span>
              <select
                className="mt-1 w-full rounded-md border border-hairline bg-obsidian-900 px-2 py-1.5 text-[12px]"
                value={datasetId}
                onChange={(e) => setDatasetId(e.target.value)}
                aria-label="Dataset"
              >
                <option value="">Select a dataset…</option>
                {rows.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} ({d.slug})
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="text-muted">Scenario</span>
              <select
                className="mt-1 w-full rounded-md border border-hairline bg-obsidian-900 px-2 py-1.5 text-[12px]"
                value={scenarioId}
                onChange={(e) => setScenarioId(e.target.value)}
                aria-label="Scenario"
              >
                {SCENARIO_IDS.map((s) => (
                  <option key={s} value={s}>
                    {s.replace(/_/g, " ")}
                  </option>
                ))}
              </select>
            </label>
            <div className="grid grid-cols-2 gap-2">
              <label className="block">
                <span className="text-muted">Cases</span>
                <Input type="number" min={1} max={500} value={count} onChange={(e) => setCount(Number(e.target.value))} aria-label="Case count" />
              </label>
              <label className="block">
                <span className="text-muted">Seed</span>
                <Input type="number" value={seed} onChange={(e) => setSeed(Number(e.target.value))} aria-label="Seed" />
              </label>
            </div>
            <Button
              type="button"
              disabled={!datasetId || mutation.isPending}
              onClick={() => mutation.mutate()}
            >
              {mutation.isPending ? "Generating…" : "Generate"}
            </Button>
            {mutation.isSuccess && (
              <p className="text-[color:var(--semantic-verified)]" role="status">
                Dataset version generated.
              </p>
            )}
            {mutation.isError && (
              <p className="text-[color:var(--semantic-critical)]" role="alert">
                Generation failed: {mutation.error instanceof LiveApiError ? mutation.error.message : "request failed"}
              </p>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

function EvaluationRuns() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const evaluations = useQuery({
    queryKey: ["foundry-evaluations"],
    enabled: live,
    queryFn: () => liveRequest<{ items: EvaluationRow[]; total: number }>("/v1/evaluations?limit=100"),
  });
  const rows = evaluations.data?.items ?? [];
  return (
    <Card>
      <CardHeader>
        <CardTitle>Evaluation runs</CardTitle>
        <CardDescription>Latest miner evaluations recorded by the API.</CardDescription>
      </CardHeader>
      <CardContent className="p-0">
        <Table className="rounded-none border-0">
          <TableHeader>
            <TableRow>
              <TableHead>Evaluation</TableHead>
              <TableHead>Miner</TableHead>
              <TableHead>Benchmark version</TableHead>
              <TableHead>Evidence</TableHead>
              <TableHead>Composite</TableHead>
              <TableHead>Recorded</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={r.id}>
                <TableCell className="font-mono text-[11px]">{r.id.slice(0, 8)}…</TableCell>
                <TableCell className="text-[11.5px]">{r.miner_display_name ?? r.miner_hotkey ?? "—"}</TableCell>
                <TableCell className="font-mono text-[11px]">{r.benchmark_version_id ?? "—"}</TableCell>
                <TableCell className="tabular">{(r.evidence_score * 100).toFixed(0)}%</TableCell>
                <TableCell className="tabular">{(r.composite * 100).toFixed(0)}%</TableCell>
                <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{utcStamp(r.created_at)}</TableCell>
              </TableRow>
            ))}
            {live && evaluations.isPending && (
              <TableRow>
                <TableCell colSpan={6} className="py-6 text-center text-muted">Loading evaluations…</TableCell>
              </TableRow>
            )}
            {live && !evaluations.isPending && rows.length === 0 && (
              <TableRow>
                <TableCell colSpan={6} className="py-6 text-center text-muted">No evaluations recorded yet.</TableCell>
              </TableRow>
            )}
            {!live && (
              <TableRow>
                <TableCell colSpan={6} className="py-6 text-center text-muted">Live API session required to list evaluation runs.</TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

export default function BenchmarkFoundryPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Research"
        title="Benchmark Foundry"
        description="Generate deterministic benchmark datasets with the foundry and inspect recorded miner evaluations."
      />
      <BenchmarkDatasetsView />
      <div className="mb-4">
        <GeneratePanel />
      </div>
      <EvaluationRuns />
    </div>
  );
}
