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
  /** Establish a session from a credential already verified against /api/v1/me. */
  signIn(input: { apiKey: string; identity: ApiIdentity }): void;
  signOut(): void;
  setRole(role: Role): void;
  updateProfile(patch: Partial<Session["user"]>): void;
}

/**
 * The signed-in identity for this tab. Persisted to SESSION storage (not
 * localStorage): a reload in the same tab keeps the session, a new tab or a
 * closed tab requires signing in again — the credential never outlives the
 * tab it was typed into. The workspace shell refuses to render without one
 * (or past its expiry) and redirects to /login. UI preferences stay in
 * stores/ui.
 */
export const useSessionStore = create<SessionState>()(
  persist(
    (set) => ({
      session: null,
      signIn: ({ apiKey, identity }) =>
        set({ session: createSession(apiKey, identity) }),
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

/** The credential for authenticated API calls from this tab, if signed in. */
export function readSessionApiKey(): string | null {
  return readPersistedSession()?.apiKey ?? null;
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
