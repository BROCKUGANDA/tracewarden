import { X } from "lucide-react";
import type { SubnetNeuron } from "./subnet-data";
import { StatusDot } from "@/components/ui/badge";
import { shortKey } from "@/lib/utils";

/** Side panel for the selected neuron. Values come from the chain-read API record. */
export function NodeDetailPanel({ node, onClose, edgeSource }: { node: SubnetNeuron | null; onClose: () => void; edgeSource?: "chain" | "inferred" | "none" | null }) {
  if (!node) {
    return (
      <aside className="panel rounded-lg p-4 text-[12px] text-muted" aria-label="Node details">
        Select a neuron in the graph to inspect its hotkey, stake, trust and emission.
      </aside>
    );
  }

  const rows: { label: string; value: React.ReactNode }[] = [
    { label: "Role", value: <span className="capitalize">{node.role}</span> },
    { label: "UID", value: <span className="font-mono">{node.uid}</span> },
    { label: "Hotkey", value: <span className="font-mono text-[11px]">{shortKey(node.hotkey, 8, 6)}</span> },
    { label: "Coldkey", value: <span className="font-mono text-[11px]">{shortKey(node.coldkey, 8, 6)}</span> },
    { label: "Status", value: <StatusDot status={node.active ? "active" : "deregistered"} label={node.active ? "active" : "inactive"} /> },
    { label: "Stake", value: <span className="tabular">{node.stake.toLocaleString(undefined, { maximumFractionDigits: 3 })} α</span> },
    { label: "Incentive", value: <span className="tabular">{node.incentive.toFixed(4)}</span> },
    { label: "Emission", value: <span className="tabular">{node.emission.toFixed(6)}</span> },
    { label: "Rank", value: <span className="tabular">{node.rank.toFixed(4)}</span> },
    { label: "Trust", value: <span className="tabular">{node.trust.toFixed(4)}</span> },
    { label: "Consensus", value: <span className="tabular">{node.consensus.toFixed(4)}</span> },
    { label: "Validator permit", value: <span>{node.validatorPermit ? "yes" : "no"}</span> },
    ...(edgeSource ? [{ label: "Edge source", value: <span>{edgeSource === "chain" ? "on-chain weights" : edgeSource === "inferred" ? "inferred (nearest validator)" : "no edges recorded"}</span> }] : []),
  ];

  return (
    <aside className="panel flex flex-col rounded-lg" aria-label={`Details for uid ${node.uid}`}>
      <div className="flex items-center justify-between gap-2 border-b border-hairline px-4 py-3">
        <div className="min-w-0">
          <p className="truncate font-display text-[14px]">UID {node.uid}</p>
          <p className="text-[10.5px] uppercase tracking-wider text-muted">{node.role} · {shortKey(node.hotkey, 6, 4)}</p>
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
      <p className="px-4 py-3 text-[10.5px] leading-relaxed text-muted">Read from the Subtensor metagraph through the TRACEWARDEN API.</p>
    </aside>
  );
}
