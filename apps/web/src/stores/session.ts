"use client";

import { useEffect, useState } from "react";
import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import type { Role } from "@/lib/api";
import {
  createSession,
  isSessionExpired,
  type Session,
  type ApiIdentity,
} from "@/lib/session";

interface SessionState {
  session: Session | null;
  /** Establish a browser identity from a credential verified by the server. */
  signIn(input: { identity: ApiIdentity }): void;
  signOut(): void;
  setRole(role: Role): void;
  updateProfile(patch: Partial<Session["user"]>): void;
}

/**
 * The verified identity for this tab. The API credential is held only in
 * the encrypted, HttpOnly server cookie; browser storage contains no secret.
 * UI preferences stay in stores/ui.
 */
export const useSessionStore = create<SessionState>()(
  persist(
    (set) => ({
      session: null,
      signIn: ({ identity }) =>
        set({ session: createSession(identity) }),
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
      storage: createJSONStorage(() => sessionStorage),
      partialize: (s) => ({ session: s.session }),
    },
  ),
);

/** Storage key zustand persists under; used for synchronous reads. */
const STORAGE_KEY = "tracewarden-session";

/**
 * Synchronous read of the persisted session (bypassing React) for non-hook
 * consumers such as the API data layer. Returns null when absent or expired.
 */
export function readPersistedSession(): Session | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { state?: { session?: Session | null } };
    const session = parsed.state?.session ?? null;
    if (!session || isSessionExpired(session)) return null;
    return session;
  } catch {
    return null;
  }
}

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
