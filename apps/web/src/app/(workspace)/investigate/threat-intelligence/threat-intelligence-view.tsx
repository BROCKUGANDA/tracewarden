"use client";

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { SeverityBadge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { THREAT_CATEGORIES, isThreatCategory } from "@tracewarden/security-taxonomy";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import type { EChartsOption } from "echarts";
import type { Severity } from "@tracewarden/shared-types";

interface Finding {
  id: string;
  created_at: string;
  finding_ref: string;
  category: string;
  severity: string;
  confidence: number;
  verification_status: string;
  summary: string;
}

interface FindingPage {
  items: Finding[];
  total: number;
  limit: number;
  offset: number;
}

const DAY_MS = 86_400_000;

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

function categoryLabel(id: string): string {
  return isThreatCategory(id) ? THREAT_CATEGORIES[id].label : id;
}

const SEVERITY_VALUES: Severity[] = ["critical", "high", "medium", "low", "info"];

function categorySeverity(id: string): Severity | null {
  if (!isThreatCategory(id)) return null;
  const severity = THREAT_CATEGORIES[id].defaultSeverity;
  return SEVERITY_VALUES.includes(severity as Severity) ? severity as Severity : null;
}

export function ThreatIntelligenceView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const findings = useQuery({
    queryKey: ["findings", apiStatus?.mode, "threat-intel"],
    enabled: live,
    queryFn: () => liveRequest<FindingPage>("/v1/findings?limit=200"),
  });

  const rows = findings.data?.items ?? [];
  const total = findings.data?.total ?? 0;

  const ranked = useMemo(() => {
    const now = Date.now();
    const last = new Map<string, number>();
    const previous = new Map<string, number>();
    for (const finding of rows) {
      const age = now - Date.parse(finding.created_at);
      const target = age <= 30 * DAY_MS ? last : age <= 60 * DAY_MS ? previous : null;
      if (!target) continue;
      target.set(finding.category, (target.get(finding.category) ?? 0) + 1);
    }
    const ids = new Set<string>([...Object.keys(THREAT_CATEGORIES), ...last.keys(), ...previous.keys()]);
    return [...ids]
      .map((id) => ({
        id,
        label: categoryLabel(id),
        severity: categorySeverity(id),
        findings30d: last.get(id) ?? 0,
        delta: (last.get(id) ?? 0) - (previous.get(id) ?? 0),
      }))
      .sort((a, b) => b.findings30d - a.findings30d || a.label.localeCompare(b.label));
  }, [rows]);

  const chartRows = ranked.filter((r) => r.findings30d > 0).slice(0, 12);
  const barOption: EChartsOption = {
    grid: { left: 150, right: 20, top: 8, bottom: 24 },
    tooltip: { trigger: "axis" },
    xAxis: { type: "value" },
    yAxis: { type: "category", inverse: true, data: chartRows.map((c) => c.label) },
    series: [{ type: "bar", data: chartRows.map((c) => c.findings30d), itemStyle: { color: "#5798FF" }, barMaxWidth: 10 }],
  };

  return (
    <div>
      <PageHeader
        eyebrow="Investigate"
        title="Threat Intelligence"
        description="Findings grouped by threat category over the last 30 days, with the taxonomy's default severity. Categories come from @tracewarden/security-taxonomy."
      />
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/findings")} />
      </div>

      {findings.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Findings could not be loaded: {errorText(findings.error)}
        </p>
      )}
      {total > rows.length && (
        <p className="mb-3 text-[11px] text-muted">
          Showing the latest {rows.length} of {total} findings; counts are a lower bound.
        </p>
      )}

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Findings by category · 30d</CardTitle>
              <CardDescription>Top 12 categories by finding volume.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {chartRows.length > 0 ? (
              <Chart option={barOption} height={360} summary="Horizontal bar chart of threat categories by 30-day finding count." />
            ) : (
              <p className="py-12 text-center text-[12px] text-muted">
                {findings.isPending ? "Loading findings…" : "No findings in the last 30 days."}
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Taxonomy</CardTitle>
            <CardDescription>Reference definitions, not workspace data.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {ranked.filter((r) => r.findings30d > 0).slice(0, 4).map((r) => {
              const category = isThreatCategory(r.id) ? THREAT_CATEGORIES[r.id] : null;
              return (
                <article key={r.id} className="rounded-md border border-hairline p-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[10.5px] text-muted">{r.id}</span>
                    {r.severity
                      ? <SeverityBadge severity={r.severity} />
                      : <span className="text-[11px] text-muted">Not classified</span>}
                  </div>
                  <h3 className="mt-1 font-display text-[13px]">{r.label}</h3>
                  <p className="mt-0.5 text-[11.5px] text-muted">{category?.description ?? "Not in the taxonomy."}</p>
                </article>
              );
            })}
            {ranked.every((r) => r.findings30d === 0) && (
              <p className="py-6 text-center text-[12px] text-muted">No categories with findings yet.</p>
            )}
          </CardContent>
        </Card>
      </div>

      <Card className="mt-3">
        <CardHeader>
          <CardTitle>Category detail</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Category</TableHead>
                <TableHead>Default severity</TableHead>
                <TableHead>Findings · 30d</TableHead>
                <TableHead>Δ vs prev 30d</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {ranked.map((c) => (
                <TableRow key={c.id}>
                  <TableCell>
                    <span className="font-medium">{c.label}</span>
                    <span className="ml-2 font-mono text-[10px] text-muted">{c.id}</span>
                  </TableCell>
                  <TableCell>
                    {c.severity
                      ? <SeverityBadge severity={c.severity} />
                      : <span className="text-[11px] text-muted">Not classified</span>}
                  </TableCell>
                  <TableCell className="tabular">{c.findings30d}</TableCell>
                  <TableCell className={c.delta >= 0 ? "tabular text-[color:var(--semantic-high)]" : "tabular text-[color:var(--semantic-verified)]"}>
                    {c.delta >= 0 ? "+" : ""}
                    {c.delta}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
