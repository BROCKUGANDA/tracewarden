"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { shortKey, utcStamp } from "@/lib/utils";
import { cn } from "@/lib/utils";

interface Neuron {
  uid: number;
  hotkey: string;
  coldkey: string;
  stake: number;
  incentive: number;
  emission: number;
  rank: number;
  trust: number;
  consensus: number;
  active: boolean;
}

interface NodePage {
  items: Neuron[];
  total: number;
}

interface Evaluation {
  id: string;
  created_at: string;
  miner_hotkey: string | null;
  evidence_score: number;
  detection_score: number | null;
  composite: number;
}

interface EvaluationPage {
  items: Evaluation[];
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

function score(value: number | null): string {
  return value === null ? "—" : value.toFixed(3);
}

export default function MinerProfilesPage() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const [selectedUid, setSelectedUid] = useState<number | null>(null);

  const miners = useQuery({
    queryKey: ["subnet-nodes", apiStatus?.mode, "miner"],
    enabled: live,
    queryFn: () => liveRequest<NodePage>("/v1/subnet/nodes?role=miner&limit=512"),
  });
  const evaluations = useQuery({
    queryKey: ["evaluations", apiStatus?.mode, "miner-profiles"],
    enabled: live,
    queryFn: () => liveRequest<EvaluationPage>("/v1/evaluations?limit=200"),
  });

  const rows = miners.data?.items ?? [];
  const selected = rows.find((m) => m.uid === selectedUid) ?? rows[0] ?? null;
  const history = selected
    ? (evaluations.data?.items ?? []).filter((e) => e.miner_hotkey === selected.hotkey)
    : [];

  return (
    <div>
      <PageHeader
        eyebrow="Network"
        title="Miner Profiles"
        description="Per-miner identity, stake and evaluation history, read from chain and the API's stored evaluations."
      />
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/subnet/nodes?role=miner")} />
      </div>

      {(miners.isError || evaluations.isError) && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          {miners.isError
            ? `Miners could not be loaded: ${errorText(miners.error)}`
            : `Evaluations could not be loaded: ${errorText(evaluations.error)}`}
        </p>
      )}

      <div className="mb-4 flex flex-wrap gap-1.5" role="list" aria-label="Miner roster">
        {rows.slice(0, 16).map((m) => (
          <button
            key={m.uid}
            type="button"
            role="listitem"
            onClick={() => setSelectedUid(m.uid)}
            aria-pressed={selected?.uid === m.uid}
            className={cn(
              "rounded-md border px-2 py-1 text-[11.5px]",
              selected?.uid === m.uid
                ? "border-signal/50 bg-signal/10 text-signal"
                : "border-hairline text-secondary hover:border-signal/30",
            )}
          >
            uid {m.uid}
          </button>
        ))}
        {rows.length === 0 && (
          <span className="text-[11.5px] text-muted">
            {miners.isPending ? "Reading miners from chain…" : live ? "No miners returned." : "Waiting for an API session…"}
          </span>
        )}
      </div>

      {selected && (
        <div className="grid gap-3 xl:grid-cols-[minmax(0,1fr)_360px]">
          <Card>
            <CardHeader>
              <div>
                <CardTitle>UID {selected.uid}</CardTitle>
                <CardDescription className="font-mono">{shortKey(selected.hotkey, 10, 8)}</CardDescription>
              </div>
              <Badge>{selected.active ? "active" : "inactive"}</Badge>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                ["Stake", selected.stake.toLocaleString(undefined, { maximumFractionDigits: 3 })],
                ["Incentive", selected.incentive.toFixed(4)],
                ["Emission", selected.emission.toFixed(4)],
                ["Rank", selected.rank.toFixed(3)],
                ["Trust", selected.trust.toFixed(3)],
                ["Consensus", selected.consensus.toFixed(3)],
                ["Coldkey", shortKey(selected.coldkey, 6, 4)],
              ].map(([k, v]) => (
                <div key={k} className="min-w-0">
                  <p className="text-[10px] uppercase tracking-wider text-muted">{k}</p>
                  <p className="truncate font-display text-[14px] tabular" title={v}>{v}</p>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Evaluation history</CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              <Table className="rounded-none border-0">
                <TableHeader>
                  <TableRow>
                    <TableHead>Evaluation</TableHead>
                    <TableHead>Composite</TableHead>
                    <TableHead>Evidence</TableHead>
                    <TableHead>Detection</TableHead>
                    <TableHead>Evaluated</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {history.map((e) => (
                    <TableRow key={e.id}>
                      <TableCell className="font-mono text-[10.5px]">{e.id.slice(0, 8)}</TableCell>
                      <TableCell className="tabular">{e.composite.toFixed(3)}</TableCell>
                      <TableCell className="tabular">{e.evidence_score.toFixed(3)}</TableCell>
                      <TableCell className="tabular">{score(e.detection_score)}</TableCell>
                      <TableCell className="whitespace-nowrap text-[10.5px] text-muted">{utcStamp(e.created_at)}</TableCell>
                    </TableRow>
                  ))}
                  {history.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={5} className="py-6 text-center text-[11.5px] text-muted">
                        No stored evaluations for this miner.
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
