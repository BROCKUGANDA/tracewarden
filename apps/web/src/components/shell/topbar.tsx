"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { Bell, ChevronRight, Command, Search } from "lucide-react";
import { matchNavItem } from "@/lib/nav";
import { CURRENT_USER } from "@/lib/api";
import { useUiStore } from "@/stores/ui";
import { cn } from "@/lib/utils";

export function Topbar() {
  const pathname = usePathname();
  const setCommandPalette = useUiStore((s) => s.setCommandPalette);
  // The role chip reflects the live session role (set by sign-in / demo-role
  // entry), not a constant - it must agree with the permission-aware nav.
  const sessionRole = useUiStore((s) => s.role);
  const match = matchNavItem(pathname);
  const [shortcut, setShortcut] = useState("Ctrl K");

  useEffect(() => {
    setShortcut(/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘K" : "Ctrl K");
  }, []);

  return (
    <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-hairline bg-obsidian-950/80 px-4 backdrop-blur">
      <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-[12px]">
        <span className="text-muted">{match?.section.title ?? "TRACEWARDEN"}</span>
        <ChevronRight className="h-3 w-3 text-muted" aria-hidden />
        <span className="truncate font-medium">{match?.item.title ?? "Command Center"}</span>
      </nav>

      <div className="ml-auto flex items-center gap-2">
        <button
          type="button"
          onClick={() => setCommandPalette(true)}
          className={cn(
            "hidden h-8 items-center gap-2 rounded-md border border-hairline bg-obsidian-900/70 px-2.5 text-[12px] text-muted hover:border-signal/40 hover:text-secondary sm:flex",
          )}
          aria-label="Open command palette"
          aria-keyshortcuts="Control+K Meta+K"
        >
          <Search className="h-3.5 w-3.5" aria-hidden />
          <span>Search or jump…</span>
          <kbd className="ml-4 rounded border border-hairline px-1.5 py-0.5 font-mono text-[10px]">{shortcut}</kbd>
        </button>
        <Link href="/overview/activity-feed" className="relative rounded-md p-2 text-muted hover:bg-obsidian-800/60 hover:text-[color:var(--wc-text-primary)]" aria-label="Notifications, 3 unread">
          <Bell className="h-4 w-4" aria-hidden />
          <span className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-[color:var(--semantic-critical)]" aria-hidden />
        </Link>
        <Link href="/settings/profile" className="flex items-center gap-2 rounded-md px-1 py-1 hover:bg-obsidian-800/60" aria-label="Account menu">
          <span aria-hidden className="grid h-7 w-7 place-items-center rounded-full bg-intelligence/20 text-[11px] font-semibold text-intelligence">
            {CURRENT_USER.name
              .split(" ")
              .map((p) => p[0])
              .join("")}
          </span>
          <span className="hidden text-[12px] leading-tight md:block">
            <span className="block">{CURRENT_USER.name}</span>
            <span className="block text-[10px] capitalize text-muted">{sessionRole}</span>
          </span>
        </Link>
      </div>
    </header>
  );
}
