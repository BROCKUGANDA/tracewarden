"use client";

import { useState } from "react";
import { Copy, Play } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";

interface Endpoint {
  method: "GET";
  path: string;
  summary: string;
}

/**
 * Real GET routes of services/api. Parameterized routes are listed for
 * reference but cannot be sent from here without an id.
 */
const ENDPOINTS: Endpoint[] = [
  { method: "GET", path: "/v1/me", summary: "Current credential identity and scopes." },
  { method: "GET", path: "/v1/traces", summary: "List submitted traces." },
  { method: "GET", path: "/v1/findings", summary: "List findings." },
  { method: "GET", path: "/v1/incidents", summary: "List incidents." },
  { method: "GET", path: "/v1/agents", summary: "List registered agents." },
  { method: "GET", path: "/v1/webhooks", summary: "List webhook endpoints." },
  { method: "GET", path: "/v1/policies", summary: "List security policies." },
  { method: "GET", path: "/v1/benchmarks/datasets", summary: "List benchmark datasets." },
  { method: "GET", path: "/v1/evaluations", summary: "Evaluation history with miner identity." },
  { method: "GET", path: "/v1/usage/summary", summary: "Metered usage for the current period." },
  { method: "GET", path: "/v1/billing/subscription", summary: "Plan, trial and period." },
  { method: "GET", path: "/v1/billing/entitlements", summary: "Features, quotas and usage." },
  { method: "GET", path: "/v1/notifications/preferences", summary: "Notification preferences." },
  { method: "GET", path: "/v1/api-credentials", summary: "API credentials (hashes and prefixes only)." },
  { method: "GET", path: "/v1/organizations/current", summary: "Current organization." },
  { method: "GET", path: "/v1/subnet/overview", summary: "On-chain subnet overview." },
  { method: "GET", path: "/v1/subnet/nodes", summary: "Metagraph neurons." },
  { method: "GET", path: "/v1/subnet/weights", summary: "On-chain weight matrix." },
  { method: "GET", path: "/v1/subnet/emissions", summary: "Per-neuron emission and stake." },
  { method: "GET", path: "/v1/audit", summary: "Audit log (owner/admin)." },
  { method: "GET", path: "/v1/gamma/balance", summary: "Gamma balance for a hotkey." },
];

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export default function ApiExplorerPage() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const [selected, setSelected] = useState<Endpoint>(ENDPOINTS[0]!);
  const [output, setOutput] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  async function run() {
    setRunning(true);
    setOutput(null);
    try {
      const result = await liveRequest<unknown>(selected.path);
      setOutput(JSON.stringify(result, null, 2).slice(0, 4000));
    } catch (error) {
      setOutput(`Error: ${errorText(error)}`);
    } finally {
      setRunning(false);
    }
  }

  const curl = `curl -s "$TRACEWARDEN_API_URL/api${selected.path}" \\\n  -H "Authorization: Bearer $TRACEWARDEN_API_KEY"`;

  return (
    <div>
      <PageHeader
        eyebrow="Developers"
        title="API Explorer"
        description="Send real GET requests through this session's API credential and inspect the response."
      />
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1")} />
      </div>

      <div className="grid gap-3 lg:grid-cols-[340px_minmax(0,1fr)]">
        <Card className="max-h-[620px] overflow-y-auto">
          <CardHeader>
            <CardTitle>Endpoints</CardTitle>
          </CardHeader>
          <CardContent className="p-1.5">
            {ENDPOINTS.map((endpoint) => (
              <button
                key={endpoint.path}
                type="button"
                onClick={() => {
                  setSelected(endpoint);
                  setOutput(null);
                }}
                aria-pressed={endpoint.path === selected.path}
                className={`flex w-full items-center gap-2 rounded px-2 py-1.5 text-left text-[11.5px] ${endpoint.path === selected.path ? "bg-obsidian-700" : "hover:bg-obsidian-800/60"}`}
              >
                <span className="w-9 shrink-0 font-mono text-[10px] font-semibold text-[color:var(--semantic-verified)]">
                  GET
                </span>
                <span className="truncate font-mono">{endpoint.path}</span>
              </button>
            ))}
          </CardContent>
        </Card>

        <div className="space-y-3">
          <Card>
            <CardHeader>
              <div>
                <CardTitle className="flex items-center gap-2 font-mono text-[13px]">
                  <span className="text-[color:var(--semantic-verified)]">GET</span>
                  {selected.path}
                </CardTitle>
                <CardDescription>{selected.summary}</CardDescription>
              </div>
              <Button size="sm" variant="primary" onClick={run} disabled={running || !live}>
                <Play className="h-3.5 w-3.5" aria-hidden /> {running ? "Running…" : "Send"}
              </Button>
            </CardHeader>
            <CardContent className="space-y-2">
              <p className="text-[10.5px] uppercase tracking-wider text-muted">Response</p>
              <pre
                className="max-h-[420px] overflow-auto rounded-md border border-hairline bg-obsidian-950 p-3 font-mono text-[11px] leading-relaxed text-secondary"
                aria-live="polite"
              >
                {output ?? "Send the request to see the live response."}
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
                  {curl}
                </pre>
                <Button
                  size="icon"
                  variant="ghost"
                  aria-label="Copy curl command"
                  onClick={() => {
                    if (typeof navigator !== "undefined" && navigator.clipboard) {
                      void navigator.clipboard.writeText(curl);
                    }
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
