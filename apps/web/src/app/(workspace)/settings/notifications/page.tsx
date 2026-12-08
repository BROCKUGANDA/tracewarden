"use client";

import { useState } from "react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Switch } from "@/components/ui/switch";
import { NOTIFICATION_SETTINGS, OBSERVATION_WINDOW } from "@/lib/api";

export default function NotificationsPage() {
  const [state, setState] = useState<Record<string, boolean>>(() => Object.fromEntries(NOTIFICATION_SETTINGS.map((n) => [n.id, n.enabled])));
  return (
    <div>
      <PageHeader eyebrow="Settings" title="Notifications" description="Choose which events reach you and through which channel." />
      <div className="mb-3">
        <SourceLabel source={{ label: "notifications (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>
      <Card className="max-w-3xl">
        <CardHeader>
          <CardTitle>Event notifications</CardTitle>
        </CardHeader>
        <CardContent className="divide-y divide-[color:var(--wc-border)] p-0">
          {NOTIFICATION_SETTINGS.map((n) => (
            <div key={n.id} className="flex items-center justify-between gap-3 px-4 py-3">
              <div className="min-w-0">
                <label htmlFor={`n-${n.id}`} className="text-[12.5px] font-medium">
                  {n.label}
                </label>
                <p className="text-[11px] text-muted">
                  {n.description} · via {n.channel}
                </p>
              </div>
              <Switch id={`n-${n.id}`} checked={state[n.id] ?? false} onCheckedChange={(v) => setState((s) => ({ ...s, [n.id]: v }))} aria-label={`Toggle ${n.label}`} />
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
