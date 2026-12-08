"use client";

import { useMemo, useState } from "react";
import { Copy, Play } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { API_ENDPOINTS, OBSERVATION_WINDOW, api } from "@/lib/api";

const METHOD_COLOR: Record<string, string> = {
  GET: "text-[color:var(--semantic-verified)]",
  POST: "text-signal",
  PATCH: "text-[color:var(--semantic-medium)]",
  DELETE: "text-[color:var(--semantic-critical)]",
};

export default function ApiExplorerPage() {
  const [selected, setSelected] = useState(API_ENDPOINTS[0]);
  const [output, setOutput] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  const sample = useMemo(() => {
    if (!selected) return "";
    if (selected.path.includes("overview")) return JSON.stringify({ netuid: 47, phase: "validation", epoch: 1284 }, null, 2);
    if (selected.path.includes("nodes") || selected.path.includes("miners")) return JSON.stringify({ count: 24, role: "miner", note: "array truncated" }, null, 2);
    return JSON.stringify({ status: "ok", endpoint: selected.path }, null, 2);
  }, [selected]);

  async function run() {
    if (!selected) return;
    setRunning(true);
    setOutput(null);
    try {
      // The active adapter is MOCK_API; this exercises the real method when one matches.
      const result = await (selected.path.includes("overview")
        ? api.getNetworkOverview()
        : selected.path.includes("validators")
          ? api.getValidators()
          : selected.path.includes("incidents")
            ? api.getIncidents()
            : Promise.resolve({ status: "ok", adapter: api.mode, endpoint: selected.path }));
      setOutput(JSON.stringify(result, null, 2).slice(0, 1400));
    } catch (err) {
      setOutput(`Error: ${(err as Error).message}`);
    } finally {
      setRunning(false);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Developers"
        title="API Explorer"
        description={`Try endpoints against the active adapter (${api.mode} · ${api.baseUrl}). Swap to the HTTP adapter to hit a live backend.`}
      />
      <div className="mb-3">
        <SourceLabel source={{ label: `api/${api.mode}`, mode: api.mode, observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>

      <div className="grid gap-3 lg:grid-cols-[340px_minmax(0,1fr)]">
        <Card className="max-h-[620px] overflow-y-auto">
          <CardHeader>
            <CardTitle>Endpoints</CardTitle>
          </CardHeader>
          <CardContent className="p-1.5">
            {API_ENDPOINTS.map((e) => (
              <button
                key={`${e.method} ${e.path}`}
                type="button"
                onClick={() => {
                  setSelected(e);
                  setOutput(null);
                }}
                aria-pressed={e.path === selected?.path}
                className={`flex w-full items-center gap-2 rounded px-2 py-1.5 text-left text-[11.5px] ${e.path === selected?.path ? "bg-obsidian-700" : "hover:bg-obsidian-800/60"}`}
              >
                <span className={`w-12 shrink-0 font-mono text-[10px] font-semibold ${METHOD_COLOR[e.method]}`}>{e.method}</span>
                <span className="truncate font-mono">{e.path}</span>
              </button>
            ))}
          </CardContent>
        </Card>

        <div className="space-y-3">
          <Card>
            <CardHeader>
              <div>
                <CardTitle className="flex items-center gap-2 font-mono text-[13px]">
                  <span className={METHOD_COLOR[selected?.method ?? "GET"]}>{selected?.method}</span>
                  {selected?.path}
                </CardTitle>
                <CardDescription>{selected?.summary} · auth {selected?.auth ? "required" : "none"}</CardDescription>
              </div>
              <Button size="sm" variant="primary" onClick={run} disabled={running}>
                <Play className="h-3.5 w-3.5" aria-hidden /> {running ? "Running…" : "Send"}
              </Button>
            </CardHeader>
            <CardContent className="space-y-2">
              <p className="text-[10.5px] uppercase tracking-wider text-muted">Response</p>
              <pre className="max-h-[420px] overflow-auto rounded-md border border-hairline bg-obsidian-950 p-3 font-mono text-[11px] leading-relaxed text-secondary" aria-live="polite">
                {output ?? sample}
              </pre>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>cURL</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="flex items-start gap-2">
                <pre className="flex-1 overflow-auto rounded-md border border-hairline bg-obsidian-950 p-3 font-mono text-[11px] text-secondary">
                  {`curl -s ${api.baseUrl}${selected?.path.replace("{hotkey}", "5F...").replace("{traceId}", "trc_7f3a91c2d8").replace("{epoch}", "1284").replace("{id}", "INC-2041")} \\\n  -H "Authorization: Bearer $TRACEWARDEN_API_KEY"`}
                </pre>
                <Button
                  size="icon"
                  variant="ghost"
                  aria-label="Copy curl command"
                  onClick={() => {
                    const text = `curl -s ${api.baseUrl}${selected?.path}`;
                    if (typeof navigator !== "undefined" && navigator.clipboard) void navigator.clipboard.writeText(text);
                  }}
                >
                  <Copy className="h-3.5 w-3.5" aria-hidden />
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
