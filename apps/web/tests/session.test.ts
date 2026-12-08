import { describe, expect, test } from "bun:test";
import { createSession, initials, isSessionExpired, nameFromEmail, SESSION_TTL_MS } from "@/lib/session";

describe("local session model", () => {
  const now = Date.UTC(2026, 11, 8, 12, 0, 0);

  test("sign-in creates a user, role and a 12-hour expiry", () => {
    const s = createSession({ email: "ada.okonkwo@example.com", role: "analyst" }, now);
    expect(s.user.email).toBe("ada.okonkwo@example.com");
    expect(s.user.name).toBe("Ada Okonkwo");
    expect(s.role).toBe("analyst");
    expect(s.signedInAt).toBe(now);
    expect(s.expiresAt).toBe(now + SESSION_TTL_MS);
  });

  test("an explicit name and organization win over derived defaults", () => {
    const s = createSession({ email: "x@y.z", role: "owner", name: " Ada ", organization: "Acme" }, now);
    expect(s.user.name).toBe("Ada");
    expect(s.user.organization).toBe("Acme");
  });

  test("sessions expire exactly at the TTL boundary", () => {
    const s = createSession({ email: "a@b.c", role: "viewer" }, now);
    expect(isSessionExpired(s, now + SESSION_TTL_MS - 1)).toBe(false);
    expect(isSessionExpired(s, now + SESSION_TTL_MS)).toBe(true);
    expect(isSessionExpired(null)).toBe(false);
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
