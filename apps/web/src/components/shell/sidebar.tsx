"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Menu } from "lucide-react";
import { SamuraiMark } from "@/components/brand/samurai-mark";
import { cn } from "@/lib/utils";
import { visibleNav } from "@/lib/nav";
import { useUiStore } from "@/stores/ui";
import { useSessionStore } from "@/stores/session";

export function Sidebar() {
  const pathname = usePathname();
  const role = useSessionStore((s) => s.session?.role ?? "viewer");
  const collapsed = useUiStore((s) => s.sidebarCollapsed);
  const toggleSidebar = useUiStore((s) => s.toggleSidebar);
  const sections = useMemo(() => visibleNav(role), [role]);
  const [mobileOpen, setMobileOpen] = useState(false);
  const mobileTriggerRef = useRef<HTMLButtonElement>(null);

  // Escape closes the mobile drawer; body scroll is locked while it is open;
  // navigation returns focus to the trigger.
  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMobileOpen(false);
        mobileTriggerRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [mobileOpen]);

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  const nav = (
    <nav aria-label="Primary" className="flex flex-col gap-5 px-2 py-4">
      {sections.map((section) => (
        <div key={section.title}>
          {!collapsed && (
            <p className="mb-1.5 px-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted" aria-hidden>
              {section.title}
            </p>
          )}
          <ul className="flex flex-col gap-0.5">
            {section.items.map((item) => {
              const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    title={collapsed ? item.title : undefined}
                    onClick={() => setMobileOpen(false)}
                    className={cn(
                      "group relative flex items-center gap-2 rounded-md px-2 py-1.5 text-[12.5px] transition-colors",
                      active
                        ? "bg-obsidian-800 text-[color:var(--wc-text-primary)] before:absolute before:left-0 before:top-1.5 before:bottom-1.5 before:w-px before:bg-signal"
                        : "text-secondary hover:bg-obsidian-800/50 hover:text-[color:var(--wc-text-primary)]",
                    )}
                  >
                    {!collapsed && <span className="truncate">{item.title}</span>}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );

  return (
    <>
      <button
        ref={mobileTriggerRef}
        type="button"
        className="fixed left-3 top-3 z-40 rounded-md border border-hairline bg-obsidian-900 p-2 md:hidden"
        aria-label="Open navigation"
        aria-expanded={mobileOpen}
        onClick={() => setMobileOpen((v) => !v)}
      >
        <SamuraiMark size={16} />
      </button>
      <aside
        className={cn(
          "z-30 hidden h-screen shrink-0 flex-col border-r border-hairline bg-obsidian-950/80 backdrop-blur md:flex",
          collapsed ? "w-[58px]" : "w-[248px]",
        )}
        aria-label="Sidebar"
      >
        <div className={cn("flex h-14 items-center gap-2 border-b border-hairline px-3", collapsed && "justify-center px-0")}>
          <span aria-hidden className="grid h-7 w-7 place-items-center rounded bg-signal/15">
            <SamuraiMark size={18} />
          </span>
          {!collapsed && (
            <div className="leading-tight">
              <p className="font-display text-[13px] font-semibold tracking-tight">TRACEWARDEN</p>
              <p className="text-[10px] uppercase tracking-[0.16em] text-muted">Agent security</p>
            </div>
          )}
        </div>
        <div className="flex-1 overflow-y-auto">{nav}</div>
        <div className="border-t border-hairline p-2">
          <button
            type="button"
            onClick={toggleSidebar}
            className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-[12px] text-muted hover:bg-obsidian-800/50 hover:text-[color:var(--wc-text-primary)]"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-pressed={collapsed}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" aria-hidden /> : <ChevronLeft className="h-4 w-4" aria-hidden />}
            {!collapsed && <span>Collapse</span>}
          </button>
        </div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-30 md:hidden">
          <button type="button" aria-label="Close navigation" className="absolute inset-0 bg-obsidian-950/70" onClick={() => setMobileOpen(false)} />
          <div className="absolute left-0 top-0 h-full w-[260px] overflow-y-auto border-r border-hairline bg-obsidian-900 pt-14">
            <div className="flex h-14 items-center gap-2 border-b border-hairline px-3">
              <span className="font-display text-[13px] font-semibold">TRACEWARDEN</span>
            </div>
            {nav}
          </div>
        </div>
      )}
    </>
  );
}
