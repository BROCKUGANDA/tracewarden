/**
 * Session bound to a REAL API identity.
 *
 * Signing in validates a TRACEWARDEN API credential (`twk_…`) against the
 * live API identity provider (`GET /api/v1/me`). The session therefore
 * carries the credential's verified tenant, organization, user email and
 * role — not a client-side preference. The credential itself lives in
 * sessionStorage for the tab's lifetime (never localStorage, never a
 * cookie), and the workspace sends you back to sign-in after 12 hours or
 * when the tab closes.
 */

import type { Role } from "./api";

/** A session lasts 12 hours, then the workspace sends you back to sign-in. */
export const SESSION_TTL_MS = 12 * 60 * 60 * 1000;

/** The subset of the API's MeOut the session keeps. */
export interface ApiIdentity {
  tenantId: string;
  organizationSlug: string;
  organizationName: string;
  userId: string;
  userEmail: string;
  role: string;
  scopes: string[];
}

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
  /** The verified credential; used for authenticated API calls from this tab. */
  apiKey: string;
  identity: ApiIdentity;
}

/** Map the API's fixed role catalog to the UI role union. Unknown -> viewer. */
export function roleFromApi(apiRole: string): Role {
  const known: Role[] = ["owner", "admin", "analyst", "developer", "viewer"];
  return (known as string[]).includes(apiRole) ? (apiRole as Role) : "viewer";
}

/** "ada.okonkwo@example.com" -> "Ada Okonkwo". */
export function nameFromEmail(email: string): string {
  const local = email.trim().split("@")[0] ?? "";
  const words = local.split(/[._-]+/).filter(Boolean);
  if (words.length === 0) return "Analyst";
  return words.map((w) => w[0]!.toUpperCase() + w.slice(1)).join(" ");
}

export function createSession(
  apiKey: string,
  identity: ApiIdentity,
  now: number = Date.now(),
): Session {
  return {
    user: {
      name: nameFromEmail(identity.userEmail),
      email: identity.userEmail,
      organization: identity.organizationName || identity.organizationSlug,
      joinedAt: new Date(now).toISOString(),
    },
    role: roleFromApi(identity.role),
    signedInAt: now,
    expiresAt: now + SESSION_TTL_MS,
    apiKey,
    identity,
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
