"use client";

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
import { utcStamp } from "@/lib/utils";

interface Dataset {
  id: string;
  created_at: string;
  name: string;
  slug: string;
  description: string;
  source: string;
}

interface DatasetPage {
  items: Dataset[];
  total: number;
}

interface Version {
  id: string;
  version: string;
  status: string;
  case_count: number;
  published_at: string | null;
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

/**
 * Adversarial cases are benchmark cases. The API stores benchmark datasets
 * and their versions, but not per-campaign breach statistics, so this page
 * shows the registered suites rather than inventing red-team results.
 */
export default function AdversarialTestingPage() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const datasets = useQuery({
    queryKey: ["benchmark-datasets", apiStatus?.mode, "adversarial"],
    enabled: live,
    queryFn: () => liveRequest<DatasetPage>("/v1/benchmarks/datasets"),
  });
  const versions = useQuery({
    queryKey: ["benchmark-versions", "adversarial", datasets.data?.items.map((d) => d.id).join(",")],
    enabled: live && (datasets.data?.items.length ?? 0) > 0,
    queryFn: async () => {
      const entries = await Promise.all(
        (datasets.data?.items ?? []).map(async (dataset) => {
          const rows = await liveRequest<Version[]>(
            `/v1/benchmarks/datasets/${encodeURIComponent(dataset.id)}/versions`,
          );
          return [dataset.id, rows] as const;
        }),
      );
      return new Map(entries);
    },
  });

  const rows = datasets.data?.items ?? [];

  return (
    <div>
      <PageHeader
        eyebrow="Research"
        title="Adversarial Testing"
        description="Adversarial cases are registered as benchmark datasets. This view lists the suites and their versions; per-campaign breach statistics are not stored by the API yet."
      />
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/benchmarks/datasets")} />
      </div>

      {(datasets.isError || versions.isError) && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          {datasets.isError
            ? `Datasets could not be loaded: ${errorText(datasets.error)}`
            : `Versions could not be loaded: ${errorText(versions.error)}`}
        </p>
      )}

      <Card>
        <CardHeader>
          <div>
            <CardTitle>Adversarial suites</CardTitle>
            <CardDescription>Every registered benchmark dataset, with its versions and case counts.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Dataset</TableHead>
                <TableHead>Source</TableHead>
                <TableHead>Registered</TableHead>
                <TableHead>Versions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((dataset) => {
                const datasetVersions = versions.data?.get(dataset.id) ?? [];
                return (
                  <TableRow key={dataset.id}>
                    <TableCell>
                      <p className="font-medium">{dataset.name}</p>
                      <p className="font-mono text-[10px] text-muted">{dataset.slug}</p>
                    </TableCell>
                    <TableCell className="text-[11.5px]">{dataset.source}</TableCell>
                    <TableCell className="whitespace-nowrap text-[11px] text-muted">
                      {utcStamp(dataset.created_at).slice(0, 10)}
                    </TableCell>
                    <TableCell>
                      <div className="flex flex-wrap gap-1">
                        {datasetVersions.map((version) => (
                          <Badge key={version.id} variant="outline">
                            {version.version} · {version.case_count} cases · {version.status}
                          </Badge>
                        ))}
                        {datasetVersions.length === 0 && <span className="text-[11px] text-muted">none</span>}
                      </div>
                    </TableCell>
                  </TableRow>
                );
              })}
              {!datasets.isPending && rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={4} className="py-8 text-center text-[11.5px] text-muted">
                    {live ? "No benchmark datasets are registered yet." : "Waiting for an API session…"}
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
