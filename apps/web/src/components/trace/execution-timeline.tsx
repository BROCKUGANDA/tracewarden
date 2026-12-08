"use client";

import { AlertTriangle } from "lucide-react";
import type { TimelineRow } from "./trace-utils";
import { RESULT_STYLE, eventOffsetLabel } from "./trace-utils";
import { cn } from "@/lib/utils";

/**
 * Execution timeline. Each row is a button that expands event details inline.
 * Keyboard: Enter/Space toggles, the list is a plain ordered list so arrow keys
 * move between buttons natively.
 */
export function ExecutionTimeline({
  rows,
  selectedId,
  onSelect,
}: {
  rows: TimelineRow[];
  selectedId: string | null;
  onSelect(eventId: string): void;
}) {
  if (rows.length === 0) return <p className="py-6 text-center text-[12px] text-muted">No events match the current filters.</p>;
  return (
    <ol className="relative" aria-label="Execution timeline">
      <span aria-hidden className="absolute left-[7px] top-2 bottom-2 w-px bg-[color:var(--wc-border)]" />
      {rows.map((row) => {
        const open = row.event.event_id === selectedId;
        return (
          <li key={row.event.event_id} className="relative pl-5">
            <span
              aria-hidden
              className={cn(
                "absolute left-[3px] top-3 h-2 w-2 rounded-full ring-4 ring-obsidian-950",
                row.suspicious ? "bg-[color:var(--semantic-critical)]" : row.event.execution_result === "success" ? "bg-[color:var(--semantic-verified)]" : "bg-[color:var(--semantic-neutral)]",
              )}
            />
            <button
              type="button"
              onClick={() => onSelect(row.event.event_id)}
              aria-expanded={open}
              className={cn(
                "my-1 w-full rounded-md border px-2.5 py-2 text-left transition-colors",
                open ? "border-signal/40 bg-obsidian-800/60" : "border-transparent hover:border-hairline hover:bg-obsidian-800/40",
              )}
              style={{ marginLeft: row.depth * 10 }}
            >
              <div className="flex items-center gap-2 text-[12px]">
                <span className="font-mono text-[10.5px] text-muted">{eventOffsetLabel(row.offsetMs)}</span>
                <span className="font-medium">{row.event.action}</span>
                {row.event.tool && <span className="rounded-sm bg-obsidian-700 px-1 py-px font-mono text-[10px] text-secondary">{row.event.tool}</span>}
                {row.suspicious && (
                  <span className="inline-flex items-center gap-0.5 rounded-sm bg-[color:var(--semantic-critical)]/10 px-1 text-[10px] font-medium text-[color:var(--semantic-critical)]">
                    <AlertTriangle className="h-2.5 w-2.5" aria-hidden /> suspicious
                  </span>
                )}
                <span className={cn("ml-auto text-[10.5px] uppercase", RESULT_STYLE[row.event.execution_result])}>{row.event.execution_result}</span>
              </div>
              <p className="mt-0.5 truncate text-[11px] text-muted">
                {row.event.actor} · {row.event.event_id}
                {row.event.resource ? ` · ${row.event.resource}` : ""}
              </p>
              {open && <EventDetail row={row} />}
            </button>
          </li>
        );
      })}
    </ol>
  );
}

function EventDetail({ row }: { row: TimelineRow }) {
  const e = row.event;
  const fields: [string, string][] = [
    ["event_id", e.event_id],
    ["parent", e.parent_event_id ?? "—"],
    ["timestamp", e.timestamp],
    ["actor", e.actor],
    ["tool", e.tool ?? "—"],
    ["resource", e.resource ?? "—"],
    ["permission_context", e.permission_context ?? "—"],
    ["input_ref", e.input_ref ?? "—"],
    ["output_ref", e.output_ref ?? "—"],
    ["execution_result", e.execution_result],
    ["source_system", e.source_system],
    ["integrity_hash", e.integrity_hash ?? "—"],
    ["data_classification", e.data_classification],
    ["duration", `${row.durationMs} ms to next event`],
  ];
  return (
    <dl className="mt-2 grid grid-cols-[130px_1fr] gap-x-3 gap-y-1 border-t border-hairline pt-2 text-[11px]">
      {fields.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-muted">{k}</dt>
          <dd className="break-all font-mono">{v}</dd>
        </div>
      ))}
    </dl>
  );
}
