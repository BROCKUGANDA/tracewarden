"use client";

import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { metricSource } from "@/lib/api-source";
import { useApiStatus, useBenchmarks } from "@/lib/use-api";

/** Benchmark datasets registered with the API (demo data only in a demo workspace). */
export function BenchmarkDatasetsView() {
  const apiStatus = useApiStatus();
  const datasets = useBenchmarks(apiStatus);
  const rows = datasets.data?.items ?? [];
  return (
    <div>
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/benchmarks/datasets")} />
      </div>
      {datasets.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Benchmark datasets could not be loaded: {datasets.error instanceof Error ? datasets.error.message : "request failed"}
        </p>
      )}
      <Card>
        <CardHeader>
          <CardTitle>Dataset versions</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Dataset</TableHead>
                <TableHead>Slug</TableHead>
                <TableHead>Source</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((d) => (
                <TableRow key={d.slug}>
                  <TableCell className="text-[11.5px]">{d.name}</TableCell>
                  <TableCell className="font-mono text-[10.5px]">{d.slug}</TableCell>
                  <TableCell className="text-[10.5px] text-muted">{d.source}</TableCell>
                </TableRow>
              ))}
              {rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={3} className="text-[11.5px] text-muted">
                    No benchmark datasets registered yet.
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
