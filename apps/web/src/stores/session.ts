"use client";

import { useEffect, useState } from "react";
import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { Role } from "@/lib/api";
import { createSession, type Session, type SignInInput, type SessionUser } from "@/lib/session";

interface SessionState {
  session: Session | null;
  signIn(input: SignInInput): void;
  signOut(): void;
  setRole(role: Role): void;
  updateProfile(patch: Partial<SessionUser>): void;
}

/**
 * The signed-in user for this browser. Persisted so a reload keeps the
 * session; the workspace shell refuses to render without one (or past its
 * expiry) and redirects to /login. UI preferences stay in stores/ui.
 */
export const useSessionStore = create<SessionState>()(
  persist(
    (set) => ({
      session: null,
      signIn: (input) => set({ session: createSession(input) }),
      signOut: () => set({ session: null }),
      setRole: (role) =>
        set((s) => (s.session ? { session: { ...s.session, role } } : s)),
      updateProfile: (patch) =>
        set((s) =>
          s.session
            ? { session: { ...s.session, user: { ...s.session.user, ...patch } } }
            : s,
        ),
    }),
    {
      name: "tracewarden-session",
      partialize: (s) => ({ session: s.session }),
    },
  ),
);

/**
 * True once the persisted session has been read from storage. The guard must
 * wait for this before deciding to redirect, or a reload would flash to
 * /login before the stored session is restored.
 */
export function useSessionHydrated(): boolean {
  const [hydrated, setHydrated] = useState(false);
  useEffect(() => {
    if (useSessionStore.persist.hasHydrated()) {
      setHydrated(true);
      return;
    }
    return useSessionStore.persist.onFinishHydration(() => setHydrated(true));
  }, []);
  return hydrated;
}
