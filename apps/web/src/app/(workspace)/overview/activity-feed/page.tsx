"use client";

import { useMemo, useState } from "react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent } from "@/components/ui/card";
import { SeverityBadge } from "@/components/ui/badge";
import { ACTIVITY_FEED, OBSERVATION_WINDOW, type ActivityEntry } from "@/lib/api";
import { relativeTime, utcStamp } from "@/lib/utils";
import { cn } from "@/lib/utils";

const KINDS: (ActivityEntry["kind"] | "all")[] = ["all", "finding", "incident", "evaluation", "registration", "deregistration", "weights", "verification"];

const KIND_COLOR: Record<ActivityEntry["kind"], string> = {
  finding: "bg-[color:var(--semantic-critical)]",
  incident: "bg-[color:var(--semantic-high)]",
  evaluation: "bg-intelligence",
  registration: "bg-[color:var(--semantic-verified)]",
  deregistration: "bg-[color:var(--semantic-neutral)]",
  weights: "bg-electric",
  verification: "bg-signal",
};

export default function ActivityFeedPage() {
  const [kind, setKind] = useState<ActivityEntry["kind"] | "all">("all");
  const items = useMemo(() => ACTIVITY_FEED.filter((a) => kind === "all" || a.kind === kind), [kind]);

  return (
    <div>
      <PageHeader eyebrow="Overview" title="Activity Feed" description="Chronological stream of findings, incidents, verifications, weight updates and registrations across the subnet." />

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="flex flex-wrap gap-1" role="group" aria-label="Filter activity by kind">
          {KINDS.map((k) => (
            <button
              key={k}
              type="button"
              onClick={() => setKind(k)}
              aria-pressed={kind === k}
              className={cn("rounded-md border px-2 py-1 text-[11.5px] capitalize", kind === k ? "border-signal/50 bg-signal/10 text-signal" : "border-hairline text-secondary hover:border-signal/30")}
            >
              {k}
            </button>
          ))}
        </div>
        <div className="ml-auto">
          <SourceLabel source={{ label: "activity/stream (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
        </div>
      </div>

      <Card>
        <CardContent className="p-0">
          <ol className="divide-y divide-[color:var(--wc-border)]" aria-label="Activity entries">
            {items.map((a) => (
              <li key={a.id} className="flex items-start gap-3 px-4 py-3">
                <span aria-hidden className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full", KIND_COLOR[a.kind])} />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-sm border border-hairline px-1.5 text-[10px] uppercase tracking-wide text-muted">{a.kind}</span>
                    {a.severity && <SeverityBadge severity={a.severity} />}
                  </div>
                  <p className="mt-1 text-[12.5px]">{a.message}</p>
                  <p className="text-[10.5px] text-muted">
                    {a.actor} · <time dateTime={a.at}>{relativeTime(a.at)}</time> · {utcStamp(a.at)}
                  </p>
                </div>
              </li>
            ))}
            {items.length === 0 && <li className="px-4 py-8 text-center text-[12px] text-muted">No activity of this kind.</li>}
          </ol>
        </CardContent>
      </Card>
    </div>
  );
}
