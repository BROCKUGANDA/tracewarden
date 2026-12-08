/**
 * Local UI session model.
 *
 * This build has no backend identity provider for the browser: the session is
 * a client-side record with a role, a signed-in time and an expiry. It is not
 * an authenticated token - the API itself is key-authenticated and
 * `/api/v1/me` reports the key's real role. The UI says so wherever the
 * session is shown as authoritative.
 */

import type { Role } from "./api";

/** A local session lasts 12 hours, then the workspace sends you back to sign-in. */
export const SESSION_TTL_MS = 12 * 60 * 60 * 1000;

export interface SessionUser {
  name: string;
  email: string;
  organization: string;
  joinedAt: string;
}

export interface Session {
  user: SessionUser;
  role: Role;
  signedInAt: number;
  expiresAt: number;
}

export interface SignInInput {
  email: string;
  role: Role;
  name?: string;
  organization?: string;
}

/** "ada.okonkwo@example.com" -> "Ada Okonkwo". */
export function nameFromEmail(email: string): string {
  const local = email.trim().split("@")[0] ?? "";
  const words = local.split(/[._-]+/).filter(Boolean);
  if (words.length === 0) return "Analyst";
  return words.map((w) => w[0]!.toUpperCase() + w.slice(1)).join(" ");
}

export function createSession(input: SignInInput, now: number = Date.now()): Session {
  return {
    user: {
      name: input.name?.trim() || nameFromEmail(input.email),
      email: input.email.trim(),
      organization: input.organization?.trim() || "Example Security Org",
      joinedAt: new Date(now).toISOString(),
    },
    role: input.role,
    signedInAt: now,
    expiresAt: now + SESSION_TTL_MS,
  };
}

export function isSessionExpired(session: Session | null, now: number = Date.now()): boolean {
  return session !== null && now >= session.expiresAt;
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .map((part) => part[0]!.toUpperCase())
    .slice(0, 2)
    .join("");
}
