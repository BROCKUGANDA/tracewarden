"use client";

import { CommandPalette } from "@/components/shell/command-palette";
import { RoleGate } from "@/components/auth/role-gate";
import { Sidebar } from "@/components/shell/sidebar";
import { Topbar } from "@/components/shell/topbar";

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative z-10 flex h-screen overflow-hidden">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar />
        <main id="main" className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-[1600px] px-4 py-5 sm:px-6">
            <RoleGate>{children}</RoleGate>
          </div>
        </main>
      </div>
      <CommandPalette />
    </div>
  );
}
