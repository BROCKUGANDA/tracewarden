"use client";

/**
 * TanStack Query hooks over the runtime data source.
 *
 * Each hook resolves the adapter from `useApiStatus`. A normal session only
 * ever sees live API data: when a live call fails the query surfaces the
 * error. Demo data is served exclusively to an explicit demo workspace (the
 * API marks those credentials with the `demo` scope), and even then it is
 * labeled as simulated.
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
import { demoDataAllowed, probeApi, sourceFor, type ApiStatus } from "./api-source";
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
  /** True only in a demo workspace, when the live source failed. */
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

/** Tenant subscription, as returned by GET /api/v1/billing/subscription. */
export interface ApiSubscription {
  plan_slug: string;
  status: string;
  effective_status: string;
  billing_interval: string;
  seats: number;
  trial_ends_at: string | null;
  current_period_start: string;
  current_period_end: string;
}

/** Current-period plan limits and usage, from GET /api/v1/billing/entitlements. */
export interface ApiEntitlements {
  plan: string;
  subscription_status: string;
  features: string[];
  quotas: Record<string, number | null>;
  usage: Record<string, number>;
  remaining: Record<string, number | null>;
}

export interface SubscriptionState {
  plan: string;
  status: string;
  seats: number;
  trialEndsAt: string | null;
  /** Whole days left in the trial, or null when there is no trial. */
  trialDaysLeft: number | null;
  periodEnd: string;
  quotas: Record<string, number | null>;
  usage: Record<string, number>;
  remaining: Record<string, number | null>;
}

export function toSubscriptionState(
  subscription: ApiSubscription,
  entitlements: ApiEntitlements | null,
): SubscriptionState {
  const trialDaysLeft =
    subscription.trial_ends_at === null
      ? null
      : Math.max(0, Math.ceil((Date.parse(subscription.trial_ends_at) - Date.now()) / 86_400_000));
  return {
    plan: entitlements?.plan ?? subscription.plan_slug,
    status: subscription.effective_status,
    seats: subscription.seats,
    trialEndsAt: subscription.trial_ends_at,
    trialDaysLeft,
    periodEnd: subscription.current_period_end,
    quotas: entitlements?.quotas ?? {},
    usage: entitlements?.usage ?? {},
    remaining: entitlements?.remaining ?? {},
  };
}

interface ApiBenchmarkDataset {
  id?: string;
  name: string;
  slug: string;
  source: string;
}

export interface BenchmarkDatasetRow {
  id?: string;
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

/** Resolve the adapter inside a query function; enabled queries are live. */
function requireAdapter(status: ApiStatus | undefined) {
  const adapter = sourceFor(status);
  if (!adapter) throw new Error("No permitted data source for this session");
  return adapter;
}

function queryKey(mode: string, key: string): string[] {
  return [key, mode];
}

async function withFallback<T, R>(
  live: () => Promise<T>,
  demo: R[],
  map: (value: T) => R[],
  detail: string,
  allowDemo: boolean,
): Promise<FallbackResult<R>> {
  try {
    return { items: map(await live()), isFallback: false, detail };
  } catch (error) {
    if (!allowDemo) throw error;
    const reason = error instanceof Error ? error.message : String(error);
    return { items: demo, isFallback: true, detail: `Live request failed (${reason}); showing demo data.` };
  }
}

function useFallbackQuery<T>(key: string[], enabled: boolean, queryFn: () => Promise<T>): UseQueryResult<T> {
  return useQuery({ queryKey: key, queryFn, enabled, staleTime: 30_000, retry: 0 });
}

export function useTraces(status: ApiStatus | undefined) {
  const demo = demoDataAllowed(status);
  return useFallbackQuery(queryKey(status?.mode ?? "unavailable", "traces"), status?.source === "live", () =>
    withFallback(
      () => requireAdapter(status).listTraces() as Promise<ApiTrace[]>,
      TRACE_SUMMARIES,
      (rows) => rows.map(toTraceSummary),
      "traces from the TRACEWARDEN API",
      demo,
    ),
  );
}

export function useTrace(
  status: ApiStatus | undefined,
  traceId: string | null,
  recordId: string | undefined,
  requestDemo: boolean,
): UseQueryResult<Trace> {
  const demo = requestDemo && demoDataAllowed(status);
  const adapter = demo ? MOCK_API : sourceFor(status);
  const lookup = demo ? traceId : recordId;
  return useQuery({
    queryKey: ["trace-detail", adapter?.mode ?? "unavailable", lookup],
    enabled: Boolean(lookup) && adapter !== null,
    queryFn: () => {
      if (!adapter) throw new Error("No permitted data source for this session");
      return adapter.getTrace(lookup as string);
    },
    retry: false,
  });
}

export function useIncidents(status: ApiStatus | undefined) {
  const demo = demoDataAllowed(status);
  return useFallbackQuery(queryKey(status?.mode ?? "unavailable", "incidents"), status?.source === "live", () =>
    withFallback(
      () => requireAdapter(status).getIncidents() as unknown as Promise<ApiIncident[]>,
      INCIDENTS,
      (rows) => rows.map(toIncident),
      "incidents from the TRACEWARDEN API",
      demo,
    ),
  );
}

export function useAgents(status: ApiStatus | undefined) {
  const demo = demoDataAllowed(status);
  return useFallbackQuery(queryKey(status?.mode ?? "unavailable", "agents"), status?.source === "live", () =>
    withFallback(
      () => requireAdapter(status).getAgents(),
      DEMO_AGENTS,
      (rows) => rows as AgentRecord[],
      "agents from the TRACEWARDEN API",
      demo,
    ),
  );
}

export function useUsage(status: ApiStatus | undefined) {
  const demo = demoDataAllowed(status);
  return useFallbackQuery(queryKey(status?.mode ?? "unavailable", "usage"), status?.source === "live", () =>
    withFallback(
      () => requireAdapter(status).getUsageSummary() as Promise<ApiUsageSummary>,
      USAGE_HISTORY,
      toUsage,
      "usage summary from the TRACEWARDEN API",
      demo,
    ),
  );
}

/**
 * The tenant's plan, trial state and current-period quotas.
 *
 * Unlike the list hooks this never falls back to demo data: a billing state
 * that cannot be read must not be replaced by an invented one.
 */
export function useSubscription(status: ApiStatus | undefined) {
  return useQuery({
    queryKey: queryKey(status?.mode ?? "unavailable", "subscription"),
    enabled: status?.source === "live",
    staleTime: 30_000,
    retry: 0,
    queryFn: async (): Promise<SubscriptionState> => {
      const adapter = requireAdapter(status);
      // Both reads are independent: fetch them together instead of paying two
      // round trips in sequence.
      const [subscription, entitlements] = await Promise.all([
        adapter.getSubscription() as Promise<ApiSubscription>,
        (adapter.getEntitlements() as Promise<ApiEntitlements>).catch(() => null),
      ]);
      return toSubscriptionState(subscription, entitlements);
    },
  });
}

export function useWebhooks(status: ApiStatus | undefined) {
  const demo = demoDataAllowed(status);
  return useFallbackQuery(queryKey(status?.mode ?? "unavailable", "webhooks"), status?.source === "live", () =>
    withFallback(
      () => requireAdapter(status).listWebhooks() as Promise<ApiWebhook[]>,
      WEBHOOKS,
      (rows) => rows.map(toWebhook),
      "webhooks from the TRACEWARDEN API",
      demo,
    ),
  );
}

export function useBenchmarks(status: ApiStatus | undefined) {
  const demo = demoDataAllowed(status);
  return useFallbackQuery(queryKey(status?.mode ?? "unavailable", "benchmarks"), status?.source === "live", () =>
    withFallback(
      () => requireAdapter(status).listBenchmarkDatasets() as Promise<{ items: ApiBenchmarkDataset[] }>,
      [] as BenchmarkDatasetRow[],
      (page) => page.items,
      "benchmark datasets from the TRACEWARDEN API",
      demo,
    ),
  );
}
