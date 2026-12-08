"use client";

import { useState } from "react";
import { Pause, Play, StepForward } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { StatusDot } from "@/components/ui/badge";
import { INVESTIGATION_SESSIONS, INVESTIGATION_STEPS, OBSERVATION_WINDOW } from "@/lib/api";
import { utcStamp } from "@/lib/utils";
import { cn } from "@/lib/utils";

const KIND_COLOR: Record<string, string> = {
  ingest: "bg-[color:var(--semantic-neutral)]",
  detect: "bg-[color:var(--semantic-medium)]",
  correlate: "bg-[color:var(--semantic-high)]",
  verify: "bg-[color:var(--semantic-verified)]",
  publish: "bg-signal",
};

export default function LiveInvestigationPage() {
  const [active, setActive] = useState(INVESTIGATION_SESSIONS[0]?.id ?? "");
  const [stepIdx, setStepIdx] = useState(2);
  const [playing, setPlaying] = useState(false);
  const session = INVESTIGATION_SESSIONS.find((s) => s.id === active) ?? INVESTIGATION_SESSIONS[0];

  const advance = () => setStepIdx((i) => Math.min(INVESTIGATION_STEPS.length - 1, i + 1));

  return (
    <div>
      <PageHeader
        eyebrow="Investigate"
        title="Live Investigation"
        description="Follow a running investigation as the pipeline ingests, detects, correlates, verifies and publishes. Step controls replay the recorded sequence; nothing is fabricated beyond the fixture."
      />

      <div className="grid gap-3 lg:grid-cols-[320px_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <CardTitle>Sessions</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5 p-2">
            {INVESTIGATION_SESSIONS.map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => setActive(s.id)}
                aria-pressed={s.id === active}
                className={cn("w-full rounded-md border px-2.5 py-2 text-left", s.id === active ? "border-signal/40 bg-obsidian-800/60" : "border-transparent hover:bg-obsidian-800/40")}
              >
                <div className="flex items-center justify-between gap-2 text-[12px]">
                  <span className="font-mono text-[10.5px] text-muted">{s.traceId}</span>
                  <StatusDot status={s.status} />
                </div>
                <p className="mt-0.5 text-[11px] text-muted">
                  {s.miner} · {utcStamp(s.startedAt)}
                </p>
                <div className="mt-1.5 h-1 rounded-full bg-obsidian-700" aria-hidden>
                  <div className="h-full rounded-full bg-signal" style={{ width: `${s.progress * 100}%` }} />
                </div>
              </button>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Pipeline · {session?.traceId}</CardTitle>
              <CardDescription>{session?.currentStep}</CardDescription>
            </div>
            <div className="flex items-center gap-1.5">
              <Button size="sm" variant="ghost" onClick={() => setPlaying((p) => !p)} aria-label={playing ? "Pause" : "Play"} aria-pressed={playing}>
                {playing ? <Pause className="h-3.5 w-3.5" aria-hidden /> : <Play className="h-3.5 w-3.5" aria-hidden />}
              </Button>
              <Button size="sm" variant="secondary" onClick={advance} disabled={stepIdx >= INVESTIGATION_STEPS.length - 1}>
                <StepForward className="h-3.5 w-3.5" aria-hidden /> Step
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            <ol className="relative space-y-3" aria-label="Investigation steps">
              <span aria-hidden className="absolute left-[6px] top-2 bottom-2 w-px bg-[color:var(--wc-border)]" />
              {INVESTIGATION_STEPS.map((step, i) => {
                const done = i <= stepIdx;
                return (
                  <li key={step.id} className="relative pl-5">
                    <span aria-hidden className={cn("absolute left-[2px] top-1.5 h-2.5 w-2.5 rounded-full ring-4 ring-obsidian-950", done ? KIND_COLOR[step.kind] : "bg-obsidian-700")} />
                    <div className={cn("rounded-md border px-2.5 py-1.5", done ? "border-hairline bg-obsidian-800/40" : "border-transparent opacity-60")}>
                      <div className="flex items-center justify-between gap-2 text-[12px]">
                        <span className="font-medium">{step.label}</span>
                        <span className="font-mono text-[10px] text-muted">{utcStamp(step.at).slice(11)}</span>
                      </div>
                      <p className="text-[11px] text-muted">{step.detail}</p>
                    </div>
                  </li>
                );
              })}
            </ol>
            <div className="mt-3 border-t border-hairline pt-2">
              <SourceLabel source={{ label: "investigations/stream (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
