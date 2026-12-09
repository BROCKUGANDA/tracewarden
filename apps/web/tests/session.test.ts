import { describe, expect, test } from "bun:test";
import {
  createSession,
  initials,
  isSessionExpired,
  nameFromEmail,
  roleFromApi,
  SESSION_TTL_MS,
  type ApiIdentity,
} from "@/lib/session";

const identity = (overrides: Partial<ApiIdentity> = {}): ApiIdentity => ({
  tenantId: "t-1",
  organizationSlug: "acme",
  organizationName: "Acme Security Operations",
  userId: "u-1",
  userEmail: "ada.okonkwo@example.com",
  role: "analyst",
  scopes: ["traces:read"],
  ...overrides,
});

describe("API-credential session model", () => {
  const now = Date.UTC(2026, 11, 8, 12, 0, 0);

  test("sign-in adopts the API-verified identity and a 12-hour expiry", () => {
    const s = createSession("twk_test", identity(), now);
    expect(s.user.email).toBe("ada.okonkwo@example.com");
    expect(s.user.name).toBe("Ada Okonkwo");
    expect(s.user.organization).toBe("Acme Security Operations");
    expect(s.role).toBe("analyst");
    expect(s.apiKey).toBe("twk_test");
    expect(s.identity.tenantId).toBe("t-1");
    expect(s.signedInAt).toBe(now);
    expect(s.expiresAt).toBe(now + SESSION_TTL_MS);
  });

  test("roleFromApi maps the API role catalog and falls back to viewer", () => {
    expect(roleFromApi("owner")).toBe("owner");
    expect(roleFromApi("admin")).toBe("admin");
    expect(roleFromApi("analyst")).toBe("analyst");
    expect(roleFromApi("developer")).toBe("developer");
    expect(roleFromApi("viewer")).toBe("viewer");
    expect(roleFromApi("root")).toBe("viewer");
    expect(roleFromApi("")).toBe("viewer");
  });

  test("sessions expire exactly at the TTL boundary", () => {
    const s = createSession("twk_test", identity({ role: "viewer" }), now);
    expect(isSessionExpired(s, now + SESSION_TTL_MS - 1)).toBe(false);
    expect(isSessionExpired(s, now + SESSION_TTL_MS)).toBe(true);
    expect(isSessionExpired(null)).toBe(false);
  });

  test("organization falls back to the slug when the name is empty", () => {
    const s = createSession("twk_test", identity({ organizationName: "" }), now);
    expect(s.user.organization).toBe("acme");
  });

  test("name derivation handles odd emails", () => {
    expect(nameFromEmail("solo@example.com")).toBe("Solo");
    expect(nameFromEmail("a_b-c@example.com")).toBe("A B C");
    expect(nameFromEmail("@example.com")).toBe("Analyst");
  });

  test("initials take the first letters of the first two words", () => {
    expect(initials("Ada Okonkwo")).toBe("AO");
    expect(initials("ada")).toBe("A");
    expect(initials("")).toBe("");
  });
});
