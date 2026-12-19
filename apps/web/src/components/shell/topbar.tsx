"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { liveRequest } from "@/lib/live";
import { Bell, ChevronDown, ChevronRight, LogOut, Search, Settings, UserRound } from "lucide-react";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { matchNavItem } from "@/lib/nav";
import { clearApiSession } from "@/lib/auth-client";
import { initials } from "@/lib/session";
import { useUiStore } from "@/stores/ui";
import { useSessionStore } from "@/stores/session";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { cn } from "@/lib/utils";

export function Topbar() {
  const pathname = usePathname();
  const router = useRouter();
  const setCommandPalette = useUiStore((s) => s.setCommandPalette);
  // The account chip reflects the live session (set by sign-in / demo-role
  // entry), not a constant - it must agree with the permission-aware nav.
  const session = useSessionStore((s) => s.session);
  const signOut = useSessionStore((s) => s.signOut);
  const match = matchNavItem(pathname);
  const [shortcut, setShortcut] = useState("Ctrl K");

  useEffect(() => {
    setShortcut(/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘K" : "Ctrl K");
  }, []);

  const user = session?.user;
  const role = session?.role ?? "viewer";
  const unread = useQuery({
    queryKey: ["notifications-unread"],
    enabled: Boolean(session),
    retry: false,
    queryFn: () =>
      liveRequest<{ count: number }>("/v1/notifications/unread-count").catch(() => null),
  });
  const unreadCount = unread.data?.count ?? 0;

  const onSignOut = async () => {
    await clearApiSession();
    signOut();
    router.push("/login");
  };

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
        <ThemeToggle />
        <Link
          href="/overview/activity-feed"
          className="relative rounded-md p-2 text-muted hover:bg-obsidian-800/60 hover:text-[color:var(--wc-text-primary)]"
          aria-label={unreadCount > 0 ? `Activity feed, ${unreadCount} unread` : "Activity feed"}
          title={unreadCount > 0 ? `${unreadCount} unread notifications` : "Activity feed"}
          onClick={() => {
            if (unreadCount > 0) {
              void liveRequest("/v1/notifications/read-all", { method: "POST" }).catch(() => null);
            }
          }}
        >
          <Bell className="h-4 w-4" aria-hidden />
          {unreadCount > 0 && (
            <span className="absolute -right-0.5 -top-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-[color:var(--semantic-critical)] px-0.5 font-mono text-[9px] font-semibold text-white" aria-hidden>
              {unreadCount > 99 ? "99+" : unreadCount}
            </span>
          )}
        </Link>

        <DropdownMenu>
          <DropdownMenuTrigger
            className="flex items-center gap-2 rounded-md px-1 py-1 hover:bg-obsidian-800/60"
            aria-label="Account menu"
          >
            <span aria-hidden className="grid h-7 w-7 place-items-center rounded-full bg-intelligence/20 text-[11px] font-semibold text-intelligence">
              {initials(user?.name ?? "Analyst")}
            </span>
            <span className="hidden text-left text-[12px] leading-tight md:block">
              <span className="block">{user?.name ?? "Signed out"}</span>
              <span className="block text-[10px] capitalize text-muted">{role}</span>
            </span>
            <ChevronDown className="hidden h-3 w-3 text-muted md:block" aria-hidden />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuLabel>Account</DropdownMenuLabel>
            <div className="px-2.5 pb-1.5 text-[11.5px] leading-tight">
              <span className="block font-medium">{user?.name}</span>
              <span className="block text-muted">{user?.email}</span>
              <span className="mt-0.5 block text-[10px] capitalize text-muted">
                {role} · {user?.organization}
              </span>
            </div>
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link href="/settings/profile">
                <UserRound className="h-3.5 w-3.5 text-muted" aria-hidden /> Profile
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem asChild>
              <Link href="/settings/appearance">
                <Settings className="h-3.5 w-3.5 text-muted" aria-hidden /> Settings
              </Link>
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem onSelect={onSignOut} className="text-[color:var(--semantic-critical)]">
              <LogOut className="h-3.5 w-3.5" aria-hidden /> Sign out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
