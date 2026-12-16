"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Command } from "lucide-react";
import { allNavItems, canAccess } from "@/lib/nav";
import { liveRequest } from "@/lib/live";
import { useUiStore } from "@/stores/ui";
import { useSessionStore } from "@/stores/session";
import { cn } from "@/lib/utils";

interface LiveTraceHit {
  id: string;
  trace_id: string;
  source_system: string;
}

interface LiveAgentHit {
  id: string;
  name: string;
  slug: string;
}

interface Entry {
  id: string;
  label: string;
  hint: string;
  href: string;
  group: string;
}

/**
 * Ctrl/Cmd+K palette. Navigates to any permitted route, project or miner.
 * Fully keyboard driven with a roving active option (aria-activedescendant).
 */
export function CommandPalette() {
  const router = useRouter();
  const open = useUiStore((s) => s.commandPaletteOpen);
  const setOpen = useUiStore((s) => s.setCommandPalette);
  const role = useSessionStore((s) => s.session?.role ?? "viewer");
  const demoWorkspace = useSessionStore((s) => (s.session?.identity?.scopes ?? []).includes("demo"));
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  // Live entity search (traces + agents) through the same-origin proxy.
  // Runs only while the palette is open with a real session; failures
  // simply yield no entity entries (navigation still works).
  const traceHits = useQuery({
    queryKey: ["palette-traces", query.trim().toLowerCase()],
    enabled: open && !demoWorkspace && query.trim().length >= 2,
    queryFn: () =>
      liveRequest<{ items: LiveTraceHit[] }>(
        `/v1/traces?limit=8&search=${encodeURIComponent(query.trim())}`,
      ).catch(() => ({ items: [] as LiveTraceHit[] })),
  });
  const agentHits = useQuery({
    queryKey: ["palette-agents"],
    enabled: open && !demoWorkspace,
    queryFn: () =>
      liveRequest<{ items: LiveAgentHit[] }>("/v1/agents?limit=8").catch(() => ({
        items: [] as LiveAgentHit[],
      })),
  });

  const entries = useMemo<Entry[]>(() => {
    const nav = allNavItems()
      .filter((i) => canAccess(role, i))
      .map((i) => ({ id: `nav:${i.href}`, label: i.title, hint: i.href, href: i.href, group: "Navigate" }));
    const traces = (traceHits.data?.items ?? []).map((t) => ({
      id: `trace:${t.id}`,
      label: t.trace_id,
      hint: `${t.source_system} · trace`,
      href: "/investigate/trace-explorer",
      group: "Traces",
    }));
    const agents = (agentHits.data?.items ?? []).map((a) => ({
      id: `agent:${a.id}`,
      label: a.name,
      hint: `${a.slug} · agent`,
      href: "/organization/agents",
      group: "Agents",
    }));
    return [...nav, ...traces, ...agents];
  }, [role, traceHits.data, agentHits.data]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return entries.slice(0, 12);
    return entries.filter((e) => `${e.label} ${e.hint} ${e.group}`.toLowerCase().includes(q)).slice(0, 20);
  }, [entries, query]);

  useEffect(() => {
    setActive(0);
  }, [query, open]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen(!open);
      } else if (e.key === "Escape" && open) {
        setOpen(false);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, setOpen]);

  useEffect(() => {
    if (open) {
      setQuery("");
      requestAnimationFrame(() => inputRef.current?.focus());
    }
  }, [open]);

  if (!open) return null;

  const go = (entry: Entry | undefined) => {
    if (!entry) return;
    setOpen(false);
    router.push(entry.href);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center pt-[12vh]" role="presentation">
      <button type="button" aria-label="Close command palette" className="absolute inset-0 bg-obsidian-950/70 backdrop-blur-sm" onClick={() => setOpen(false)} />
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Command palette"
        className="relative w-full max-w-xl overflow-hidden rounded-lg border border-hairline bg-obsidian-900 shadow-2xl animate-fade-in"
      >
        <div className="flex items-center gap-2 border-b border-hairline px-3">
          <Command className="h-4 w-4 text-muted" aria-hidden />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            role="combobox"
            aria-expanded
            aria-controls="cmdk-list"
            aria-activedescendant={filtered[active] ? `cmdk-${filtered[active].id}` : undefined}
            aria-autocomplete="list"
            placeholder="Search pages, projects, miners…"
            className="h-11 flex-1 bg-transparent text-[13px] placeholder:text-muted focus:outline-none"
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") {
                e.preventDefault();
                setActive((a) => Math.min(filtered.length - 1, a + 1));
              } else if (e.key === "ArrowUp") {
                e.preventDefault();
                setActive((a) => Math.max(0, a - 1));
              } else if (e.key === "Enter") {
                e.preventDefault();
                go(filtered[active]);
              }
            }}
          />
          <kbd className="rounded border border-hairline px-1.5 py-0.5 font-mono text-[10px] text-muted">esc</kbd>
        </div>
        <ul id="cmdk-list" role="listbox" aria-label="Results" className="max-h-[52vh] overflow-y-auto p-1.5">
          {filtered.length === 0 && <li className="px-3 py-6 text-center text-[12px] text-muted">No matches for “{query}”.</li>}
          {filtered.map((entry, i) => (
            <li
              key={entry.id}
              id={`cmdk-${entry.id}`}
              role="option"
              aria-selected={i === active}
              onMouseEnter={() => setActive(i)}
              onClick={() => go(entry)}
              className={cn("flex cursor-pointer items-center gap-3 rounded px-2.5 py-2 text-[12.5px]", i === active ? "bg-obsidian-700" : "hover:bg-obsidian-800/70")}
            >
              <span className="w-16 shrink-0 text-[10px] uppercase tracking-wider text-muted">{entry.group}</span>
              <span className="flex-1 truncate">{entry.label}</span>
              <span className="hidden truncate font-mono text-[10.5px] text-muted sm:block">{entry.hint}</span>
              <ArrowRight className="h-3 w-3 text-muted" aria-hidden />
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
