"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { utcStamp } from "@/lib/utils";
import { cn } from "@/lib/utils";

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

export default function ScenarioLibraryPage() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<string | null>(null);

  const datasets = useQuery({
    queryKey: ["benchmark-datasets", apiStatus?.mode],
    enabled: live,
    queryFn: () => liveRequest<DatasetPage>("/v1/benchmarks/datasets"),
  });

  const rows = datasets.data?.items ?? [];
  const activeId = selected ?? rows[0]?.id ?? null;

  const versions = useQuery({
    queryKey: ["benchmark-versions", activeId],
    enabled: live && activeId !== null,
    queryFn: () =>
      liveRequest<Version[]>(`/v1/benchmarks/datasets/${encodeURIComponent(activeId as string)}/versions`),
  });

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((d) => `${d.name} ${d.slug} ${d.description} ${d.source}`.toLowerCase().includes(q));
  }, [rows, query]);

  const active = rows.find((d) => d.id === activeId) ?? null;

  return (
    <div>
      <PageHeader
        eyebrow="Research"
        title="Scenario Library"
        description="Benchmark datasets registered with the API and their versions. Each dataset groups the scenarios used for evaluation."
      />
      <OfflineBanner />

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="relative min-w-[240px] max-w-md flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted" aria-hidden />
          <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search datasets…" aria-label="Search datasets" className="pl-8" />
        </div>
        <SourceLabel source={metricSource(apiStatus, "/api/v1/benchmarks/datasets")} />
      </div>

      {(datasets.isError || versions.isError) && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          {datasets.isError
            ? `Datasets could not be loaded: ${errorText(datasets.error)}`
            : `Versions could not be loaded: ${errorText(versions.error)}`}
        </p>
      )}

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="grid gap-2 md:grid-cols-2" role="list" aria-label="Benchmark datasets">
          {filtered.map((d) => (
            <button
              key={d.id}
              type="button"
              role="listitem"
              onClick={() => setSelected(d.id)}
              aria-pressed={d.id === activeId}
              className={cn(
                "rounded-md border px-3 py-2 text-left",
                d.id === activeId ? "border-signal/40 bg-obsidian-800/60" : "border-hairline hover:bg-obsidian-800/40",
              )}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-[10px] text-muted">{d.slug}</span>
                <Badge variant="outline">{d.source}</Badge>
              </div>
              <h3 className="mt-1 font-display text-[13px]">{d.name}</h3>
              <p className="mt-0.5 text-[11.5px] text-muted">{d.description || "No description."}</p>
              <p className="mt-1 text-[10px] text-muted">registered {utcStamp(d.created_at).slice(0, 10)}</p>
            </button>
          ))}
          {!datasets.isPending && filtered.length === 0 && (
            <p className="py-10 text-center text-[12px] text-muted md:col-span-2">
              {live ? (query ? `No dataset matches “${query}”.` : "No benchmark datasets are registered yet.") : "Waiting for an API session…"}
            </p>
          )}
        </div>

        <Card>
          <CardHeader>
            <CardTitle className="text-[14px]">{active ? active.name : "Versions"}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5">
            {versions.data?.map((v) => (
              <div key={v.id} className="rounded-md border border-hairline px-2.5 py-2 text-[11.5px]">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono">{v.version}</span>
                  <Badge>{v.status}</Badge>
                </div>
                <p className="mt-0.5 text-[10.5px] text-muted">
                  {v.case_count} case{v.case_count === 1 ? "" : "s"} ·{" "}
                  {v.published_at ? `published ${utcStamp(v.published_at).slice(0, 10)}` : "not published"}
                </p>
              </div>
            ))}
            {active && versions.data?.length === 0 && (
              <p className="py-3 text-[11.5px] text-muted">This dataset has no versions yet.</p>
            )}
            {!active && <p className="text-[11.5px] text-muted">Select a dataset.</p>}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
