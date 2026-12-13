"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { OfflineBanner } from "@/components/data/offline-banner";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge, VerificationBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Label, Textarea } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { relativeTime, utcStamp } from "@/lib/utils";
import type { VerificationStatus } from "@tracewarden/shared-types";

/** GET/POST /v1/remediation/verifications (accepts ?status=). */
interface VerificationRecord {
  id: string;
  created_at: string;
  updated_at: string;
  finding_id: string | null;
  incident_id: string | null;
  status: string;
  detail: Record<string, unknown>;
}

const VERIFICATION_STATUSES: VerificationStatus[] = [
  "pending",
  "verified",
  "partially_verified",
  "unsupported",
  "contradicted",
];

function isVerificationStatus(value: string): value is VerificationStatus {
  return (VERIFICATION_STATUSES as string[]).includes(value);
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

export function VerificationHistoryView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const queryClient = useQueryClient();

  const [findingId, setFindingId] = useState("");
  const [incidentId, setIncidentId] = useState("");
  const [status, setStatus] = useState<VerificationStatus>("pending");
  const [detailText, setDetailText] = useState("{}");

  const verifications = useQuery({
    queryKey: ["remediation-verifications", apiStatus?.mode],
    enabled: live,
    queryFn: () => liveRequest<VerificationRecord[]>("/v1/remediation/verifications"),
  });

  const create = useMutation({
    mutationFn: () =>
      liveRequest<VerificationRecord>("/v1/remediation/verifications", {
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
      await queryClient.invalidateQueries({ queryKey: ["remediation-verifications"] });
    },
  });

  const rows = verifications.data ?? [];
  const counts = rows.reduce<Record<string, number>>((acc, row) => {
    acc[row.status] = (acc[row.status] ?? 0) + 1;
    return acc;
  }, {});

  return (
    <div>
      <OfflineBanner />
      <div className="mb-3 flex flex-wrap items-center gap-3 text-[11px] text-muted">
        <span>{rows.length} verification records</span>
        <SourceLabel source={metricSource(apiStatus, "/api/v1/remediation/verifications")} />
      </div>

      {verifications.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Verification records could not be loaded: {errorText(verifications.error)}
        </p>
      )}

      <div className="mb-4 grid gap-3 sm:grid-cols-5">
        {VERIFICATION_STATUSES.map((value) => (
          <Card key={value}>
            <CardContent className="py-3">
              <VerificationBadge status={value} />
              <p className="mt-1 font-display text-[20px] tabular">{counts[value] ?? 0}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card className="mb-4">
        <CardHeader>
          <div>
            <CardTitle>Record a verification</CardTitle>
            <CardDescription>
              How a validator judged a finding or incident. Evidence is attached in the detail payload.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <Label htmlFor="verification-finding">Finding ID (optional)</Label>
              <Input
                id="verification-finding"
                value={findingId}
                onChange={(e) => setFindingId(e.target.value)}
                placeholder="finding UUID"
              />
            </div>
            <div>
              <Label htmlFor="verification-incident">Incident ID (optional)</Label>
              <Input
                id="verification-incident"
                value={incidentId}
                onChange={(e) => setIncidentId(e.target.value)}
                placeholder="incident UUID"
              />
            </div>
            <div>
              <Label htmlFor="verification-status">Status</Label>
              <Select
                value={status}
                onValueChange={(value) => isVerificationStatus(value) && setStatus(value)}
              >
                <SelectTrigger id="verification-status" aria-label="Verification status">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {VERIFICATION_STATUSES.map((value) => (
                    <SelectItem key={value} value={value}>
                      {value.replace(/_/g, " ")}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <div>
            <Label htmlFor="verification-detail">Detail JSON</Label>
            <Textarea
              id="verification-detail"
              value={detailText}
              onChange={(e) => setDetailText(e.target.value)}
              className="font-mono text-[11.5px]"
              spellCheck={false}
            />
          </div>
          <Button variant="primary" disabled={!live || create.isPending} onClick={() => create.mutate()}>
            {create.isPending ? "Recording…" : "Record verification"}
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
          <CardTitle>Verification records · {rows.length}</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Record</TableHead>
                <TableHead>Finding</TableHead>
                <TableHead>Incident</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Detail</TableHead>
                <TableHead>Created</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((record) => (
                <TableRow key={record.id}>
                  <TableCell className="font-mono text-[11px]">{record.id}</TableCell>
                  <TableCell className="font-mono text-[10.5px] text-muted">{record.finding_id ?? "—"}</TableCell>
                  <TableCell className="font-mono text-[10.5px] text-muted">{record.incident_id ?? "—"}</TableCell>
                  <TableCell>
                    {isVerificationStatus(record.status) ? (
                      <VerificationBadge status={record.status} />
                    ) : (
                      <Badge>{record.status}</Badge>
                    )}
                  </TableCell>
                  <TableCell
                    className="max-w-[260px] truncate font-mono text-[10.5px] text-muted"
                    title={JSON.stringify(record.detail)}
                  >
                    {JSON.stringify(record.detail)}
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-[10.5px] text-muted" title={utcStamp(record.created_at)}>
                    {relativeTime(record.created_at)}
                  </TableCell>
                </TableRow>
              ))}
              {rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={6} className="py-8 text-center text-[11.5px] text-muted" role="status">
                    {!live
                      ? "Waiting for an API session…"
                      : verifications.isPending
                        ? "Loading verification records…"
                        : "No verification records yet. Record one above."}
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
