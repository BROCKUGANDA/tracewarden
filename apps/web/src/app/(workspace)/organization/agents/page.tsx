"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { configuredApi, metricSource } from "@/lib/api-source";
import { useAgents, useApiStatus } from "@/lib/use-api";
import { relativeTime } from "@/lib/utils";
import { Bot, ShieldAlert } from "lucide-react";

export default function AgentsPage() {
  const apiStatus = useApiStatus();
  const agents = useAgents(apiStatus);
  const queryClient = useQueryClient();
  const rows = agents.data?.items ?? [];
  const isDemo = apiStatus?.source !== "live";

  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [framework, setFramework] = useState("");
  const [tools, setTools] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function register(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await configuredApi().createAgent({
        name: name.trim(),
        slug: slug.trim(),
        ...(framework.trim() ? { framework: framework.trim() } : {}),
        declared_tools: tools
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
      });
      setName("");
      setSlug("");
      setFramework("");
      setTools("");
      await queryClient.invalidateQueries({ queryKey: ["agents"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Organization"
        title="Agent Registry"
        description="Registered agents with declared identity and permissions, compared against tool use observed on linked traces. Declared metadata is self-asserted — observed tools come from trace records."
      />
      <OfflineBanner />
      {agents.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Agents could not be loaded: {agents.error instanceof Error ? agents.error.message : "request failed"}
        </p>
      )}

      <div className="mb-3 flex items-center gap-2">
        <span role="status" className="text-[11.5px] text-muted">
          {agents.isPending ? "loading agents…" : `${rows.length} registered`}
        </span>
        <div className="ml-auto">
          <SourceLabel source={metricSource(apiStatus, "/api/v1/agents")} />
        </div>
      </div>

      <div className="grid gap-2">
        {rows.map((a) => (
          <Card key={a.id}>
            <CardContent className="flex flex-wrap items-start gap-3 py-3">
              <span aria-hidden className={a.undeclaredTools.length ? "text-[color:var(--semantic-medium)]" : "text-[color:var(--semantic-verified)]"}>
                {a.undeclaredTools.length ? <ShieldAlert className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="font-display text-[13px]">{a.name}</h3>
                  <span className="font-mono text-[10.5px] text-muted">{a.slug}</span>
                  <Badge>{a.status}</Badge>
                  {a.undeclaredTools.length > 0 && (
                    <Badge className="border-[color:var(--semantic-medium)]/50 text-[color:var(--semantic-medium)]">
                      {a.undeclaredTools.length} undeclared tool{a.undeclaredTools.length === 1 ? "" : "s"}
                    </Badge>
                  )}
                </div>
                <p className="mt-1 text-[10.5px] text-muted">
                  {a.framework || "framework unset"} · {a.modelProvider || "provider unset"} {a.modelVersion} · {a.environmentKind} · {a.traceCount} linked trace{a.traceCount === 1 ? "" : "s"} · registered {relativeTime(a.registeredAt)}
                </p>
                <p className="mt-1 text-[11px] text-secondary">
                  Declared tools: {a.declaredTools.length ? a.declaredTools.join(", ") : "none declared"}
                </p>
                <p className="text-[11px] text-secondary">
                  Observed tools: {a.observedTools.length ? a.observedTools.join(", ") : "none observed yet"}
                </p>
                {a.undeclaredTools.length > 0 && (
                  <p className="text-[11px] text-[color:var(--semantic-medium)]">
                    Used without declaration: {a.undeclaredTools.join(", ")}
                  </p>
                )}
              </div>
            </CardContent>
          </Card>
        ))}
        {rows.length === 0 && !agents.isPending && (
          <p className="rounded-lg border border-dashed border-hairline py-10 text-center text-[12px] text-muted">
            No agents registered yet. Register one below, then link traces by sending agent_id at ingestion.
          </p>
        )}
      </div>

      <Card className="mt-4">
        <CardContent className="py-4">
          <h3 className="font-display text-[13px]">Register an agent</h3>
          <p className="mb-3 mt-1 text-[11.5px] text-muted">
            {isDemo
              ? "No live API session — this demo entry is not persisted. Sign in with an API credential to register for real."
              : "Declared identity is recorded as asserted; it is not proof of runtime integrity."}
          </p>
          <form onSubmit={register} className="grid gap-2 sm:grid-cols-2">
            <label className="text-[11px] text-secondary">
              Name
              <Input value={name} onChange={(e) => setName(e.target.value)} required maxLength={200} placeholder="Research Agent" className="mt-1" />
            </label>
            <label className="text-[11px] text-secondary">
              Slug
              <Input value={slug} onChange={(e) => setSlug(e.target.value)} required maxLength={80} pattern="[a-z0-9][a-z0-9-]*" placeholder="research-agent" className="mt-1" />
            </label>
            <label className="text-[11px] text-secondary">
              Framework
              <Input value={framework} onChange={(e) => setFramework(e.target.value)} maxLength={80} placeholder="langgraph" className="mt-1" />
            </label>
            <label className="text-[11px] text-secondary">
              Declared tools (comma-separated)
              <Input value={tools} onChange={(e) => setTools(e.target.value)} placeholder="read_file, web_search" className="mt-1" />
            </label>
            <div className="flex items-center gap-3 sm:col-span-2">
              <Button type="submit" disabled={busy || isDemo}>
                {busy ? "Registering…" : "Register agent"}
              </Button>
              {error && <span role="alert" className="text-[11.5px] text-[color:var(--semantic-critical)]">{error}</span>}
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
