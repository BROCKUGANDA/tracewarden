"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { OfflineBanner } from "@/components/data/offline-banner";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { utcStamp } from "@/lib/utils";

/** GET/PUT /v1/settings/privacy. */
interface PrivacySettings {
  id: string;
  created_at: string;
  updated_at: string;
  data_retention_days: number;
  training_opt_out: boolean;
  region: string;
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export function DataPrivacyView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const queryClient = useQueryClient();

  const [retention, setRetention] = useState("");
  const [optOut, setOptOut] = useState(false);
  const [region, setRegion] = useState("");

  const privacy = useQuery({
    queryKey: ["privacy-settings", apiStatus?.mode],
    enabled: live,
    queryFn: () => liveRequest<PrivacySettings>("/v1/settings/privacy"),
  });

  useEffect(() => {
    if (!privacy.data) return;
    setRetention(String(privacy.data.data_retention_days));
    setOptOut(privacy.data.training_opt_out);
    setRegion(privacy.data.region);
  }, [privacy.data]);

  const save = useMutation({
    mutationFn: () =>
      liveRequest<PrivacySettings>("/v1/settings/privacy", {
        method: "PUT",
        body: JSON.stringify({
          data_retention_days: Number(retention),
          training_opt_out: optOut,
          region: region.trim(),
        }),
      }),
    onSuccess: async (updated) => {
      queryClient.setQueryData(["privacy-settings", apiStatus?.mode], updated);
      await queryClient.invalidateQueries({ queryKey: ["privacy-settings"] });
    },
  });

  const retentionValue = Number(retention);
  const retentionValid =
    retention.trim() !== "" && Number.isInteger(retentionValue) && retentionValue >= 0 && retentionValue <= 3650;
  const regionValid = /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(region.trim());
  const canSave = live && retentionValid && regionValid && !save.isPending;

  return (
    <div>
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/settings/privacy")} />
      </div>

      {privacy.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Privacy settings could not be loaded: {errorText(privacy.error)}
        </p>
      )}

      <Card className="max-w-3xl">
        <CardHeader>
          <div>
            <CardTitle>Data handling</CardTitle>
            <CardDescription>Retention, model-training opt-out and data residency for this organization.</CardDescription>
          </div>
          {privacy.data && (
            <span className="text-[10.5px] text-muted">Updated {utcStamp(privacy.data.updated_at)}</span>
          )}
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid items-center gap-2 sm:grid-cols-[1fr_180px]">
            <div>
              <Label htmlFor="retention-days">Data retention (days)</Label>
              <p className="text-[11px] text-muted">
                How long traces, findings and incidents are kept. 0–3650 days.
              </p>
            </div>
            <Input
              id="retention-days"
              type="number"
              min={0}
              max={3650}
              value={retention}
              onChange={(e) => setRetention(e.target.value)}
              disabled={!live || privacy.isPending}
            />
          </div>

          <div className="grid items-center gap-2 sm:grid-cols-[1fr_180px]">
            <div>
              <Label htmlFor="training-opt-out">Opt out of model training</Label>
              <p className="text-[11px] text-muted">
                When enabled, this organization&apos;s data is excluded from training.
              </p>
            </div>
            <Switch
              id="training-opt-out"
              checked={optOut}
              onCheckedChange={setOptOut}
              disabled={!live || privacy.isPending}
              aria-label="Opt out of model training"
            />
          </div>

          <div className="grid items-center gap-2 sm:grid-cols-[1fr_180px]">
            <div>
              <Label htmlFor="region">Region</Label>
              <p className="text-[11px] text-muted">
                Data residency region, e.g. <span className="font-mono">us-east-1</span> or{" "}
                <span className="font-mono">eu-west-2</span>.
              </p>
            </div>
            <Input
              id="region"
              value={region}
              onChange={(e) => setRegion(e.target.value)}
              disabled={!live || privacy.isPending}
              maxLength={32}
            />
          </div>

          {!retentionValid && retention.trim() !== "" && (
            <p className="text-[11px] text-[color:var(--semantic-medium)]" role="status">
              Retention must be a whole number between 0 and 3650.
            </p>
          )}
          {!regionValid && region.trim() !== "" && (
            <p className="text-[11px] text-[color:var(--semantic-medium)]" role="status">
              Region must be lowercase letters, digits and dashes (e.g. us-east-1).
            </p>
          )}

          <div className="flex items-center gap-3">
            <Button variant="primary" disabled={!canSave} onClick={() => save.mutate()}>
              {save.isPending ? "Saving…" : "Save changes"}
            </Button>
            {save.isSuccess && !save.isPending && (
              <span className="text-[11px] text-[color:var(--semantic-verified)]" role="status">
                Saved.
              </span>
            )}
          </div>
          {save.isError && (
            <p className="text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
              Save failed: {errorText(save.error)}
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
