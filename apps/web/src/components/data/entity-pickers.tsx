"use client";

import { useQuery } from "@tanstack/react-query";
import { Label } from "@/components/ui/input";
import { liveRequest } from "@/lib/live";
import { useApiStatus } from "@/lib/use-api";

interface FindingHit {
  id: string;
  finding_ref: string;
  severity: string;
  category: string;
}

interface IncidentHit {
  id: string;
  title: string;
  severity: string;
}

const selectCls =
  "w-full rounded-md border border-hairline bg-obsidian-900 px-2 py-1.5 text-[12px] text-foreground disabled:opacity-50";

/** Live finding selector (database IDs, tenant-scoped via the API session). */
export function FindingPicker({
  id,
  value,
  onChange,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
}) {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const findings = useQuery({
    queryKey: ["picker-findings"],
    enabled: live,
    queryFn: () => liveRequest<{ items: FindingHit[] }>("/v1/findings?limit=100"),
  });
  return (
    <div>
      <Label htmlFor={id}>Finding (optional)</Label>
      <select
        id={id}
        className={selectCls}
        value={value}
        disabled={!live}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">{live ? "No finding selected" : "Live session required"}</option>
        {(findings.data?.items ?? []).map((f) => (
          <option key={f.id} value={f.id}>
            {f.finding_ref} · {f.severity} · {f.category}
          </option>
        ))}
      </select>
    </div>
  );
}

/** Live incident selector (database IDs, tenant-scoped via the API session). */
export function IncidentPicker({
  id,
  value,
  onChange,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
}) {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const incidents = useQuery({
    queryKey: ["picker-incidents"],
    enabled: live,
    queryFn: () => liveRequest<{ items: IncidentHit[] }>("/v1/incidents?limit=100"),
  });
  return (
    <div>
      <Label htmlFor={id}>Incident (optional)</Label>
      <select
        id={id}
        className={selectCls}
        value={value}
        disabled={!live}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">{live ? "No incident selected" : "Live session required"}</option>
        {(incidents.data?.items ?? []).map((i) => (
          <option key={i.id} value={i.id}>
            {i.title} · {i.severity}
          </option>
        ))}
      </select>
    </div>
  );
}
