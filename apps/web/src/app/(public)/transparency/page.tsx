"use client";

import { useEffect, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { utcStamp } from "@/lib/utils";

interface Metric {
  value: number | null;
  n: number;
  window: string;
  source: string;
  observed_at: string;
}

interface Transparency {
  generated_at: string;
  checks_version: string;
  benchmark_version: string;
  scoring_weights: Record<string, number>;
  limitations: string[];
  metrics: Record<string, Metric>;
}

function fmt(value: number | null): string {
  if (value === null) return "—";
  return Number.isInteger(value) ? String(value) : value.toFixed(3);
}

export default function TransparencyPage() {
  const [data, setData] = useState<Transparency | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/public/transparency", { credentials: "same-origin" })
      .then(async (res) => {
        if (!res.ok) throw new Error(`Transparency data unavailable (${res.status})`);
        return (await res.json()) as Transparency;
      })
      .then((json) => {
        if (!cancelled) setData(json);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "request failed");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const weights = data ? Object.entries(data.scoring_weights) : [];

  return (
    <div className="mx-auto w-full max-w-5xl px-4 py-14 sm:px-6">
      <p className="mb-4 font-mono text-[11px] uppercase tracking-[0.16em] text-secondary">
        Public methodology
      </p>
      <h1 className="font-display text-3xl font-semibold leading-tight tracking-tight sm:text-4xl">
        Transparency Center
      </h1>
      <p className="mt-4 max-w-2xl text-[14px] leading-relaxed text-secondary">
        How TRACEWARDEN measures miner performance, what the current samples contain, and where
        the measurement is known to be weak. Every number below carries its sample size, window,
        source table, and observation time; missing data is shown as unavailable, never zero.
      </p>

      {error && (
        <p className="mt-6 text-[13px] text-[color:var(--semantic-critical)]" role="alert">
          {error}
        </p>
      )}
      {!data && !error && (
        <p className="mt-6 text-[13px] text-muted" role="status">
          Loading transparency metrics…
        </p>
      )}

      {data && (
        <>
          <p className="mt-6 font-mono text-[11px] text-muted">
            Generated {utcStamp(data.generated_at)} · checks v{data.checks_version} · benchmark v
            {data.benchmark_version}
          </p>

          <Card className="mt-4">
            <CardHeader>
              <CardTitle>Scoring weights (composite)</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-2 text-[12px] sm:grid-cols-3">
              {weights.map(([name, weight]) => (
                <p key={name} className="font-mono">
                  {name}: <span className="tabular">{weight.toFixed(2)}</span>
                </p>
              ))}
            </CardContent>
          </Card>

          <Card className="mt-4">
            <CardHeader>
              <CardTitle>Metrics</CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              <div className="overflow-x-auto">
                <table className="w-full text-[12px]">
                  <thead>
                    <tr className="border-b border-hairline text-left text-[10.5px] uppercase tracking-wider text-muted">
                      <th scope="col" className="px-4 py-2">Metric</th>
                      <th scope="col" className="px-4 py-2 text-right">Value</th>
                      <th scope="col" className="px-4 py-2 text-right">n</th>
                      <th scope="col" className="px-4 py-2">Window</th>
                      <th scope="col" className="px-4 py-2">Source</th>
                      <th scope="col" className="px-4 py-2">Observed</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(data.metrics).map(([name, m]) => (
                      <tr key={name} className="border-b border-hairline last:border-0">
                        <td className="px-4 py-2 font-mono text-[11px]">{name}</td>
                        <td className="px-4 py-2 text-right tabular">
                          {m.value === null ? (
                            <span className="text-muted" title={m.n === 0 ? "No samples in window" : undefined}>
                              unavailable
                            </span>
                          ) : (
                            fmt(m.value)
                          )}
                        </td>
                        <td className="px-4 py-2 text-right tabular">{m.n}</td>
                        <td className="px-4 py-2 font-mono text-[11px] text-muted">{m.window}</td>
                        <td className="px-4 py-2 font-mono text-[11px] text-muted">{m.source}</td>
                        <td className="whitespace-nowrap px-4 py-2 text-[11px] text-muted">{utcStamp(m.observed_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          <Card className="mt-4">
            <CardHeader>
              <CardTitle>Known limitations</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="list-disc space-y-1.5 pl-5 text-[12.5px] leading-relaxed text-secondary">
                {data.limitations.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
