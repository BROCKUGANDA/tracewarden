"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { OfflineBanner } from "@/components/data/offline-banner";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Input, Label, Textarea } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { relativeTime, utcStamp } from "@/lib/utils";

/** GET/POST /v1/remediation/replays (accepts ?status=). */
interface ReplayRecord {
  id: string;
  created_at: string;
  updated_at: string;
  finding_id: string | null;
  incident_id: string | null;
  status: string;
  detail: Record<string, unknown>;
}

const REPLAY_STATUSES = ["pending", "running", "completed", "failed"] as const;
type ReplayStatus = (typeof REPLAY_STATUSES)[number];

function isReplayStatus(value: string): value is ReplayStatus {
  return (REPLAY_STATUSES as readonly string[]).includes(value);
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

export function ReplayLabView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const queryClient = useQueryClient();

  const [findingId, setFindingId] = useState("");
  const [incidentId, setIncidentId] = useState("");
  const [status, setStatus] = useState<ReplayStatus>("pending");
  const [detailText, setDetailText] = useState("{}");

  const replays = useQuery({
    queryKey: ["remediation-replays", apiStatus?.mode],
    enabled: live,
    queryFn: () => liveRequest<ReplayRecord[]>("/v1/remediation/replays"),
  });

  const create = useMutation({
    mutationFn: () =>
      liveRequest<ReplayRecord>("/v1/remediation/replays", {
        method: "POST",
        body: JSON.stringify({
          finding_id: findingId.trim() === "" ? null : findingId.trim(),
          incident_id: incidentId.trim() === "" ? null : incidentId.trim(),
          status,
          detail: parseDetail(detailText),
        }),
      }),
    onSuccess: async () => {
      setFindingId("");
      setIncidentId("");
      setStatus("pending");
      setDetailText("{}");
      await queryClient.invalidateQueries({ queryKey: ["remediation-replays"] });
    },
  });

  const rows = replays.data ?? [];

  return (
    <div>
      <OfflineBanner />
      <div className="mb-3 flex flex-wrap items-center gap-3 text-[11px] text-muted">
        <span>{rows.length} replay records</span>
        <SourceLabel source={metricSource(apiStatus, "/api/v1/remediation/replays")} />
      </div>

      {replays.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Replay records could not be loaded: {errorText(replays.error)}
        </p>
      )}

      <Card className="mb-4">
        <CardHeader>
          <div>
            <CardTitle>Record a replay</CardTitle>
            <CardDescription>
              A replay run against a finding or incident, kept for the remediation lab.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <Label htmlFor="replay-finding">Finding ID (optional)</Label>
              <Input
                id="replay-finding"
                value={findingId}
                onChange={(e) => setFindingId(e.target.value)}
                placeholder="finding UUID"
              />
            </div>
            <div>
              <Label htmlFor="replay-incident">Incident ID (optional)</Label>
              <Input
                id="replay-incident"
                value={incidentId}
                onChange={(e) => setIncidentId(e.target.value)}
                placeholder="incident UUID"
              />
            </div>
            <div>
              <Label htmlFor="replay-status">Status</Label>
              <Select value={status} onValueChange={(value) => isReplayStatus(value) && setStatus(value)}>
                <SelectTrigger id="replay-status" aria-label="Replay status">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {REPLAY_STATUSES.map((value) => (
                    <SelectItem key={value} value={value}>
                      {value}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <div>
            <Label htmlFor="replay-detail">Detail JSON</Label>
            <Textarea
              id="replay-detail"
              value={detailText}
              onChange={(e) => setDetailText(e.target.value)}
              className="font-mono text-[11.5px]"
              spellCheck={false}
            />
          </div>
          <Button variant="primary" disabled={!live || create.isPending} onClick={() => create.mutate()}>
            {create.isPending ? "Recording…" : "Record replay"}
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
          <CardTitle>Replay history · {rows.length}</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Record</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Finding</TableHead>
                <TableHead>Incident</TableHead>
                <TableHead>Detail</TableHead>
                <TableHead>Created</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((replay) => (
                <TableRow key={replay.id}>
                  <TableCell className="font-mono text-[11px]">{replay.id}</TableCell>
                  <TableCell className="capitalize">{replay.status}</TableCell>
                  <TableCell className="font-mono text-[10.5px] text-muted">{replay.finding_id ?? "—"}</TableCell>
                  <TableCell className="font-mono text-[10.5px] text-muted">{replay.incident_id ?? "—"}</TableCell>
                  <TableCell
                    className="max-w-[260px] truncate font-mono text-[10.5px] text-muted"
                    title={JSON.stringify(replay.detail)}
                  >
                    {JSON.stringify(replay.detail)}
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-[10.5px] text-muted" title={utcStamp(replay.created_at)}>
                    {relativeTime(replay.created_at)}
                  </TableCell>
                </TableRow>
              ))}
              {rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={6} className="py-8 text-center text-[11.5px] text-muted" role="status">
                    {!live
                      ? "Waiting for an API session…"
                      : replays.isPending
                        ? "Loading replay records…"
                        : "No replay records yet. Record one above."}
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
