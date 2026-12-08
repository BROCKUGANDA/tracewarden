"use client";

import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { OBSERVATION_WINDOW, SCENARIOS } from "@/lib/api";
import { getThreatCategory } from "@tracewarden/security-taxonomy";

export default function ScenarioLibraryPage() {
  const [query, setQuery] = useState("");
  const [difficulty, setDifficulty] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return SCENARIOS.filter(
      (s) => (!difficulty || s.difficulty === difficulty) && (!q || `${s.name} ${s.description} ${s.category} ${s.tags.join(" ")}`.toLowerCase().includes(q)),
    );
  }, [query, difficulty]);

  return (
    <div>
      <PageHeader eyebrow="Research" title="Scenario Library" description="Reusable attack scenarios that drive benchmarks and adversarial testing. Each scenario is a normalized trace with a known ground-truth outcome." />

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="relative min-w-[240px] max-w-md flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted" aria-hidden />
          <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search scenarios…" aria-label="Search scenarios" className="pl-8" />
        </div>
        <div className="flex gap-1" role="group" aria-label="Filter by difficulty">
          {[null, "standard", "hard", "adversarial"].map((d) => (
            <button
              key={d ?? "all"}
              type="button"
              onClick={() => setDifficulty(d)}
              aria-pressed={difficulty === d}
              className={`rounded-md border px-2 py-1 text-[11.5px] capitalize ${difficulty === d ? "border-signal/50 bg-signal/10 text-signal" : "border-hairline text-secondary hover:border-signal/30"}`}
            >
              {d ?? "all"}
            </button>
          ))}
        </div>
        <SourceLabel source={{ label: "scenarios (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>

      <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
        {filtered.map((s) => {
          const cat = getThreatCategory(s.category);
          return (
            <Card key={s.id} className="flex flex-col">
              <CardContent className="flex flex-1 flex-col gap-1.5 py-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[10px] text-muted">{s.id}</span>
                  <Badge variant={s.difficulty === "adversarial" ? "signal" : "outline"}>{s.difficulty}</Badge>
                </div>
                <h3 className="font-display text-[13px]">{s.name}</h3>
                <p className="text-[11.5px] text-muted">{s.description}</p>
                <div className="mt-auto flex flex-wrap items-center gap-1.5 pt-1">
                  <Badge variant="neutral">{cat?.label ?? s.category}</Badge>
                  <span className="text-[10.5px] text-muted">{s.eventCount} events</span>
                  {s.tags.map((t) => (
                    <span key={t} className="font-mono text-[10px] text-muted">
                      #{t}
                    </span>
                  ))}
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>
      {filtered.length === 0 && <p className="py-10 text-center text-[12px] text-muted">No scenarios match.</p>}
    </div>
  );
}
