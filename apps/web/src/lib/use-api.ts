"use client";

/**
 * TanStack Query hooks over the runtime data source.
 *
 * Each hook resolves the adapter from `useApiStatus` (the live API when
 * reachable, else clearly-labeled demo data) and maps the API payload onto the
 * typed UI records. When a live call fails the hook falls back to demo data and
 * `isFallback` is true, which pages surface as an offline banner.
 */
import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import {
  DEMO_AGENTS,
  INCIDENTS,
  MOCK_API,
  TRACE_SUMMARIES,
  USAGE_HISTORY,
  WEBHOOKS,
  type AgentRecord,
  type Incident,
  type TraceSummary,
  type UsageRecord,
  type Webhook,
} from "./api";
import { probeApi, sourceFor, type ApiStatus } from "./api-source";
import type { Severity } from "@tracewarden/shared-types";
import type { Trace } from "@tracewarden/shared-types";

export function useApiStatus(): ApiStatus | undefined {
  const [status, setStatus] = useState<ApiStatus | undefined>(undefined);
  useEffect(() => {
    let cancelled = false;
    void probeApi().then((s) => {
      if (!cancelled) setStatus(s);
    });
    return () => {
      cancelled = true;
    };
  }, []);
  return status;
}

export interface FallbackResult<T> {
  items: T[];
  /** True when the live source failed and demo data is shown instead. */
  isFallback: boolean;
  detail: string;
}

interface ApiTrace {
  id: string;
  trace_id: string;
  source_system: string;
  submitted_at: string;
  event_count: number;
}

interface ApiIncident {
  id: string;
  incident_ref: string;
  title: string;
  severity: string;
  status: string;
  opened_at: string;
  summary: string;
}

interface ApiWebhook {
  id: string;
  url: string;
  events: string[];
  is_active: boolean;
  failure_count: number;
  last_delivery_at: string | null;
  attempted_count?: number | null;
  successful_count?: number | null;
}

export interface ApiUsageSummary {
  period_start: string | null;
  period_end: string | null;
  metrics: { metric: string; quantity: number; records: number }[];
  total_records: number;
}

interface ApiBenchmarkDataset {
  name: string;
  slug: string;
  source: string;
}

export interface BenchmarkDatasetRow {
  name: string;
  slug: string;
  source: string;
}

const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];
const INCIDENT_STATUSES: Incident["status"][] = ["open", "triage", "contained", "resolved"];

export function toIncident(row: ApiIncident): Incident {
  const status = row.status === "closed" ? "resolved" : row.status;
  return {
    id: row.incident_ref,
    title: row.title,
    severity: SEVERITIES.includes(row.severity as Severity) ? (row.severity as Severity) : "info",
    status: INCIDENT_STATUSES.includes(status as Incident["status"]) ? (status as Incident["status"]) : "open",
    category: "incident",
    openedAt: row.opened_at,
    owner: "sec-ops",
    affectedMiner: null,
    evidenceCount: 0,
    summary: row.summary,
  };
}

export function toTraceSummary(row: ApiTrace): TraceSummary {
  return {
    recordId: row.id,
    traceId: row.trace_id,
    sourceSystem: row.source_system,
    submittedAt: row.submitted_at,
    eventCount: row.event_count,
    suspiciousCount: null,
    findings: null,
    severity: null,
    status: "unknown",
  };
}

export function toWebhook(row: ApiWebhook): Webhook {
  const status: Webhook["status"] = !row.is_active ? "paused" : row.failure_count > 0 ? "failing" : "active";
  const hasDeliveryTotals =
    Number.isInteger(row.attempted_count) &&
    Number.isInteger(row.successful_count) &&
    (row.attempted_count ?? 0) > 0 &&
    (row.successful_count ?? -1) >= 0 &&
    (row.successful_count ?? Infinity) <= (row.attempted_count ?? 0);
  return {
    id: row.id,
    url: row.url,
    events: row.events,
    status,
    lastDelivery: row.last_delivery_at,
    successRate: hasDeliveryTotals
      ? (row.successful_count as number) / (row.attempted_count as number)
      : null,
  };
}

/** Daily usage rows from the API's usage summary (one aggregated row). */
export function toUsage(summary: ApiUsageSummary): UsageRecord[] {
  const byMetric = new Map(summary.metrics.map((m) => [m.metric, m.quantity]));
  return [
    {
      day: (summary.period_end ?? new Date().toISOString()).slice(0, 10),
      apiRequests: byMetric.get("api_requests") ?? 0,
      tracesIngested: byMetric.get("traces_ingested") ?? 0,
      benchmarkRuns: byMetric.get("analysis_runs") ?? 0,
    },
  ];
}

async function withFallback<T, R>(
  live: () => Promise<T>,
  demo: R[],
  map: (value: T) => R[],
  detail: string,
): Promise<FallbackResult<R>> {
  try {
    return { items: map(await live()), isFallback: false, detail };
  } catch (error) {
    const reason = error instanceof Error ? error.message : String(error);
    return { items: demo, isFallback: true, detail: `Live request failed (${reason}); showing demo data.` };
  }
}

function useFallbackQuery<T>(key: string[], enabled: boolean, queryFn: () => Promise<T>): UseQueryResult<T> {
  return useQuery({ queryKey: key, queryFn, enabled, staleTime: 30_000, retry: 0 });
}

export function useTraces(status: ApiStatus | undefined) {
  const adapter = sourceFor(status);
  return useFallbackQuery(["traces", adapter.mode], status?.source === "live", () =>
    withFallback(
      () => adapter.listTraces() as Promise<ApiTrace[]>,
      TRACE_SUMMARIES,
      (rows) => rows.map(toTraceSummary),
      "traces from the TRACEWARDEN API",
    ),
  );
}

export function useTrace(
  status: ApiStatus | undefined,
  traceId: string | null,
  recordId: string | undefined,
  useDemo: boolean,
): UseQueryResult<Trace> {
  const adapter = useDemo ? MOCK_API : sourceFor(status);
  const lookup = useDemo ? traceId : recordId;
  return useQuery({
    queryKey: ["trace-detail", adapter.mode, lookup],
    enabled: Boolean(lookup) && (useDemo || status?.source === "live"),
    queryFn: () => adapter.getTrace(lookup as string),
    retry: false,
  });
}

export function useIncidents(status: ApiStatus | undefined) {
  const adapter = sourceFor(status);
  return useFallbackQuery(["incidents", adapter.mode], status?.source === "live", () =>
    withFallback(
      () => adapter.getIncidents() as unknown as Promise<ApiIncident[]>,
      INCIDENTS,
      (rows) => rows.map(toIncident),
      "incidents from the TRACEWARDEN API",
    ),
  );
}

export function useAgents(status: ApiStatus | undefined) {
  const adapter = sourceFor(status);
  return useFallbackQuery(["agents", adapter.mode], status?.source === "live", () =>
    withFallback(
      () => adapter.getAgents(),
      DEMO_AGENTS,
      (rows) => rows as AgentRecord[],
      "agents from the TRACEWARDEN API",
    ),
  );
}

export function useUsage(status: ApiStatus | undefined) {
  const adapter = sourceFor(status);
  return useFallbackQuery(["usage", adapter.mode], status?.source === "live", () =>
    withFallback(
      () => adapter.getUsageSummary() as Promise<ApiUsageSummary>,
      USAGE_HISTORY,
      toUsage,
      "usage summary from the TRACEWARDEN API",
    ),
  );
}

export function useWebhooks(status: ApiStatus | undefined) {
  const adapter = sourceFor(status);
  return useFallbackQuery(["webhooks", adapter.mode], status?.source === "live", () =>
    withFallback(
      () => adapter.listWebhooks() as Promise<ApiWebhook[]>,
      WEBHOOKS,
      (rows) => rows.map(toWebhook),
      "webhooks from the TRACEWARDEN API",
    ),
  );
}

export function useBenchmarks(status: ApiStatus | undefined) {
  const adapter = sourceFor(status);
  return useFallbackQuery(["benchmarks", adapter.mode], status?.source === "live", () =>
    withFallback(
      () => adapter.listBenchmarkDatasets() as Promise<{ items: ApiBenchmarkDataset[] }>,
      [] as BenchmarkDatasetRow[],
      (page) => page.items,
      "benchmark datasets from the TRACEWARDEN API",
    ),
  );
}
