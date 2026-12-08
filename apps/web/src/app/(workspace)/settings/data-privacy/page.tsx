"use client";

import { useState } from "react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { PRIVACY_SETTINGS, OBSERVATION_WINDOW } from "@/lib/api";

export default function DataPrivacyPage() {
  const [values, setValues] = useState<Record<string, string>>(() => Object.fromEntries(PRIVACY_SETTINGS.map((p) => [p.id, p.value])));
  return (
    <div>
      <PageHeader eyebrow="Settings" title="Data Privacy" description="Retention, telemetry, redaction and data residency for this organization." />
      <div className="mb-3">
        <SourceLabel source={{ label: "privacy/settings (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>
      <Card className="max-w-3xl">
        <CardHeader>
          <CardTitle>Data handling</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {PRIVACY_SETTINGS.map((p) => (
            <div key={p.id} className="grid items-center gap-2 sm:grid-cols-[1fr_180px]">
              <div>
                <p className="text-[12.5px] font-medium">{p.label}</p>
                <p className="text-[11px] text-muted">{p.description}</p>
              </div>
              <Select value={values[p.id]} onValueChange={(v) => setValues((s) => ({ ...s, [p.id]: v }))}>
                <SelectTrigger aria-label={p.label}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {p.options.map((o) => (
                    <SelectItem key={o} value={o}>
                      {o}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
