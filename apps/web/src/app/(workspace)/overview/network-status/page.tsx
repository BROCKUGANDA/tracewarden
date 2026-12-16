"use client";

import { useQuery } from "@tanstack/react-query";
import { PageHeader, SectionTitle } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { StatusDot } from "@/components/ui/badge";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource, withStale } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { utcStamp } from "@/lib/utils";

interface SubnetOverview {
  netuid: number;
  network: string;
  block: number;
  captured_at: string;
  validator_count: number;
  miner_count: number;
  active_miner_count: number;
  total_stake: number;
  total_emission: number;
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export default function NetworkStatusPage() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const overview = useQuery({
    queryKey: ["subnet-overview", apiStatus?.mode],
    enabled: live,
    queryFn: () => liveRequest<SubnetOverview>("/v1/subnet/overview"),
  });
  const data = overview.data;

  const services = [
    {
      name: "API session",
      status: live ? ("healthy" as const) : apiStatus?.source === "error" ? ("offline" as const) : ("degraded" as const),
      detail: apiStatus?.detail ?? "Checking the session…",
    },
    {
      name: "Subnet chain read",
      status: overview.isError ? ("offline" as const) : data ? ("healthy" as const) : ("degraded" as const),
      detail: overview.isError
        ? errorText(overview.error)
        : data
          ? `${data.network} · block ${data.block.toLocaleString()}`
          : "Reading metagraph…",
    },
  ];

  return (
    <div>
      <PageHeader
        eyebrow="Overview"
        title="Network Status"
        description="Subnet identity and service health from the API and the Subtensor chain."
      />
      <OfflineBanner />
      <div className="mb-4">
        <SourceLabel source={withStale(metricSource(apiStatus, "/api/v1/subnet/overview"), overview.dataUpdatedAt)} />
      </div>

      <Card className="mb-6">
        <CardHeader>
          <div>
            <CardTitle>{data ? `Subnet ${data.netuid}` : "Subnet"}</CardTitle>
            <CardDescription>
              {data ? `network ${data.network} · captured ${utcStamp(data.captured_at)}` : "No chain snapshot yet."}
            </CardDescription>
          </div>
          <span className="rounded-sm border border-hairline px-2 py-0.5 font-mono text-[10.5px] text-muted">
            block {data ? data.block.toLocaleString() : "—"}
          </span>
        </CardHeader>
        <CardContent className="grid gap-4 py-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Validators", data ? String(data.validator_count) : "—"],
            ["Miners", data ? String(data.miner_count) : "—"],
            ["Active miners", data ? String(data.active_miner_count) : "—"],
            ["Total stake", data ? `${data.total_stake.toLocaleString(undefined, { maximumFractionDigits: 2 })} α` : "—"],
            ["Total emission", data ? data.total_emission.toFixed(4) : "—"],
            ["Netuid", data ? String(data.netuid) : "—"],
            ["Network", data?.network ?? "—"],
            ["Captured", data ? utcStamp(data.captured_at).slice(0, 10) : "—"],
          ].map(([k, v]) => (
            <div key={k}>
              <p className="text-[10.5px] uppercase tracking-wider text-muted">{k}</p>
              <p className="font-display text-[15px] capitalize tabular">{v}</p>
            </div>
          ))}
        </CardContent>
      </Card>

      <section aria-labelledby="ns-health">
        <SectionTitle id="ns-health" hint="live probe">
          Service health
        </SectionTitle>
        <Card>
          <CardContent className="divide-y divide-[color:var(--wc-border)] p-0">
            {services.map((service) => (
              <div key={service.name} className="flex items-center justify-between gap-3 px-4 py-2.5 text-[12.5px]">
                <span className="font-medium">{service.name}</span>
                <span className="min-w-0 flex-1 truncate text-right text-[11px] text-muted" title={service.detail}>
                  {service.detail}
                </span>
                <StatusDot status={service.status} />
              </div>
            ))}
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
