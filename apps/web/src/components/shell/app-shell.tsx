"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { CommandPalette } from "@/components/shell/command-palette";
import { RoleGate } from "@/components/auth/role-gate";
import { UnavailablePanel } from "@/components/data/unavailable-panel";
import { clearApiSession } from "@/lib/auth-client";
import { isDemoOnlyRoute } from "@/lib/demo-routes";
import { Sidebar } from "@/components/shell/sidebar";
import { Topbar } from "@/components/shell/topbar";
import { isSessionExpired } from "@/lib/session";
import { useSessionHydrated, useSessionStore } from "@/stores/session";

/**
 * Workspace session guard. Without a session (or past its 12-hour expiry) the
 * shell redirects to sign-in instead of rendering privileged pages under a
 * default role. The API's key authentication remains the real boundary.
 *
 * Views that still render demo fixtures are hidden from normal sessions: only
 * an explicit demo workspace (the API's `demo` scope) may see them.
 */
export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const hydrated = useSessionHydrated();
  const session = useSessionStore((s) => s.session);
  const signOut = useSessionStore((s) => s.signOut);
  const expired = isSessionExpired(session);
  const identity = session?.identity;
  const scopes = identity?.scopes ?? [];

  useEffect(() => {
    if (!hydrated) return;
    if (!session || expired || !identity) {
      if (expired || (session && !identity)) signOut();
      void clearApiSession();
      router.replace("/login");
    }
  }, [hydrated, session, identity, expired, router, signOut]);

  if (!hydrated || !session || expired || !identity) {
    return (
      <div className="grid min-h-screen place-items-center" aria-busy="true" aria-label="Checking session">
        <span className="text-[12px] text-muted">Checking session…</span>
      </div>
    );
  }

  const demoWorkspace = scopes.includes("demo");
  const demoOnlyView = isDemoOnlyRoute(pathname);

  return (
    <div className="relative z-10 flex h-screen overflow-hidden">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar />
        <main id="main" className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-[1600px] px-4 py-5 sm:px-6">
            {demoOnlyView && !demoWorkspace ? (
              <UnavailablePanel pathname={pathname ?? ""} />
            ) : (
              <RoleGate>{children}</RoleGate>
            )}
          </div>
        </main>
      </div>
      <CommandPalette />
    </div>
  );
}
