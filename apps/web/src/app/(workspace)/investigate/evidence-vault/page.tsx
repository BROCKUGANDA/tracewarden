"use client";

import { useMemo, useState } from "react";
import { Search, Lock } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { EVIDENCE_ITEMS, OBSERVATION_WINDOW } from "@/lib/api";
import { utcStamp } from "@/lib/utils";
import { cn } from "@/lib/utils";

const CLASS_COLOR: Record<string, string> = {
  public: "text-[color:var(--semantic-verified)]",
  internal: "text-[color:var(--semantic-neutral)]",
  confidential: "text-[color:var(--semantic-medium)]",
  restricted: "text-[color:var(--semantic-critical)]",
};

export default function EvidenceVaultPage() {
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(EVIDENCE_ITEMS[0]?.id ?? "");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return EVIDENCE_ITEMS;
    return EVIDENCE_ITEMS.filter((e) => `${e.id} ${e.traceId} ${e.eventId} ${e.relationship} ${e.summary}`.toLowerCase().includes(q));
  }, [query]);

  const active = EVIDENCE_ITEMS.find((e) => e.id === selected) ?? filtered[0] ?? null;

  return (
    <div>
      <PageHeader eyebrow="Investigate" title="Evidence Vault" description="Tamper-evident evidence items captured from traces, with data classification and integrity hashes. Restricted evidence is access-controlled." />

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="relative min-w-[240px] max-w-md flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted" aria-hidden />
          <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search evidence by id, trace, event…" aria-label="Search evidence" className="pl-8" />
        </div>
        <SourceLabel source={{ label: "evidence/vault (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-1.5" role="list" aria-label="Evidence items">
          {filtered.map((e) => (
            <button
              key={e.id}
              type="button"
              role="listitem"
              onClick={() => setSelected(e.id)}
              aria-pressed={e.id === active?.id}
              className={cn("w-full rounded-md border px-3 py-2 text-left", e.id === active?.id ? "border-signal/40 bg-obsidian-800/60" : "border-hairline hover:bg-obsidian-800/40")}
            >
              <div className="flex flex-wrap items-center gap-2 text-[12px]">
                <span className="font-mono text-[10.5px] text-muted">{e.id}</span>
                <span className="flex items-center gap-1">
                  <Lock className="h-3 w-3" aria-hidden />
                  <span className={cn("text-[10.5px]", CLASS_COLOR[e.classification])}>{e.classification}</span>
                </span>
                <span className="ml-auto font-mono text-[10.5px] text-muted">{e.eventId}</span>
                {e.supporting ? <Badge variant="signal">supporting</Badge> : <Badge variant="outline">context</Badge>}
              </div>
              <p className="mt-0.5 text-[11px] text-muted">{e.relationship}</p>
            </button>
          ))}
          {filtered.length === 0 && <p className="py-8 text-center text-[12px] text-muted">No evidence matches “{query}”.</p>}
        </div>

        <Card>
          <CardContent className="space-y-2 text-[12px]">
            {active ? (
              <>
                <p className="font-display text-[14px]">{active.id}</p>
                <p className="text-muted">{active.summary}</p>
                <dl className="space-y-1 border-t border-hairline pt-2 text-[11px]">
                  {[
                    ["trace", active.traceId],
                    ["event", active.eventId],
                    ["relationship", active.relationship],
                    ["classification", active.classification],
                    ["sha256", active.sha256],
                    ["captured", utcStamp(active.capturedAt)],
                  ].map(([k, v]) => (
                    <div key={k} className="flex justify-between gap-3">
                      <dt className="text-muted">{k}</dt>
                      <dd className="truncate text-right font-mono">{v}</dd>
                    </div>
                  ))}
                </dl>
              </>
            ) : (
              <p className="text-muted">Select an evidence item.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
