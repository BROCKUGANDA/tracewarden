import { X } from "lucide-react";
import type { SubnetNode } from "@/lib/api";
import { StatusDot } from "@/components/ui/badge";
import { shortKey } from "@/lib/utils";

/** Side panel for the selected subnet node. Values come from the typed node record. */
export function NodeDetailPanel({ node, onClose }: { node: SubnetNode | null; onClose: () => void }) {
  if (!node) {
    return (
      <aside className="panel rounded-lg p-4 text-[12px] text-muted" aria-label="Node details">
        Select a node in the graph to inspect its hotkey, endpoint status, latency and benchmark score.
      </aside>
    );
  }

  const rows: { label: string; value: React.ReactNode }[] = [
    { label: "Role", value: <span className="capitalize">{node.role}</span> },
    { label: "UID", value: <span className="font-mono">{node.uid}</span> },
    { label: "Hotkey", value: <span className="font-mono text-[11px]">{shortKey(node.hotkey, 8, 6)}</span> },
    { label: "Endpoint", value: <StatusDot status={node.endpointStatus} /> },
    { label: "Latency", value: <span className="tabular">{node.latencyMs} ms</span> },
    { label: "Benchmark score", value: <span className="tabular">{node.score.toFixed(3)}</span> },
    { label: "Stake", value: <span className="tabular">{node.stake.toLocaleString()} τ</span> },
    { label: "Region", value: <span className="font-mono text-[11px]">{node.region}</span> },
    { label: "Version", value: <span className="font-mono text-[11px]">{node.version}</span> },
  ];

  return (
    <aside className="panel flex flex-col rounded-lg" aria-label={`Details for ${node.displayName}`}>
      <div className="flex items-center justify-between gap-2 border-b border-hairline px-4 py-3">
        <div className="min-w-0">
          <p className="truncate font-display text-[14px]">{node.displayName}</p>
          <p className="text-[10.5px] uppercase tracking-wider text-muted">{node.role} · uid {node.uid}</p>
        </div>
        <button type="button" onClick={onClose} className="rounded p-1 text-muted hover:bg-obsidian-800 hover:text-[color:var(--wc-text-primary)]" aria-label="Clear selection">
          <X className="h-3.5 w-3.5" aria-hidden />
        </button>
      </div>
      <dl className="divide-y divide-[color:var(--wc-border)]">
        {rows.map((r) => (
          <div key={r.label} className="flex items-center justify-between gap-3 px-4 py-2 text-[12px]">
            <dt className="text-muted">{r.label}</dt>
            <dd className="text-right">{r.value}</dd>
          </div>
        ))}
      </dl>
      <p className="px-4 py-3 text-[10.5px] leading-relaxed text-muted">Subnet-derived values (stake, score) are simulated demo data for netuid 47.</p>
    </aside>
  );
}
