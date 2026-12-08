import { describe, expect, test } from "bun:test";
import { canAccessPath, restrictedPaths } from "../src/lib/nav";
import { SECURITY_HEADERS } from "../src/lib/security-headers";

describe("role-gated navigation", () => {
  test("viewers are blocked from admin pages by direct URL", () => {
    for (const path of [
      "/organization/team",
      "/organization/roles-permissions",
      "/organization/audit-center",
      "/developers/api-credentials",
      "/settings/data-privacy",
    ]) {
      expect(canAccessPath("viewer", path)).toBe(false);
      expect(canAccessPath("owner", path)).toBe(true);
    }
  });

  test("developer role opens credentials but not team admin", () => {
    expect(canAccessPath("developer", "/developers/api-credentials")).toBe(true);
    expect(canAccessPath("developer", "/organization/team")).toBe(false);
  });

  test("analyst keeps operator pages, loses admin pages", () => {
    expect(canAccessPath("analyst", "/investigate/evidence-vault")).toBe(true);
    expect(canAccessPath("analyst", "/organization/usage-billing")).toBe(false);
  });

  test("deeper segments inherit the restricted item", () => {
    expect(canAccessPath("viewer", "/organization/team/members/123")).toBe(false);
  });

  test("owner is restricted from nothing", () => {
    expect(restrictedPaths("owner")).toEqual([]);
  });
  test("admins keep privileged pages; lower roles lose them", () => {
    expect(restrictedPaths("admin")).toEqual([]);
    for (const role of ["analyst", "developer", "viewer"] as const) {
      expect(restrictedPaths(role).length).toBeGreaterThan(0);
    }
  });
});

describe("security headers", () => {
  test("hardening headers are present", () => {
    const byKey = new Map(SECURITY_HEADERS.map((h) => [h.key, h.value]));
    expect(byKey.get("X-Frame-Options")).toBe("DENY");
    expect(byKey.get("X-Content-Type-Options")).toBe("nosniff");
    expect(byKey.get("Content-Security-Policy")).toContain("frame-ancestors 'none'");
    expect(byKey.get("Content-Security-Policy")).toContain("connect-src 'self'");
    expect(byKey.get("Strict-Transport-Security")).toContain("includeSubDomains");
    expect(byKey.get("Referrer-Policy")).toBeTruthy();
    expect(byKey.get("Permissions-Policy")).toBeTruthy();
  });

  test("no duplicate header keys", () => {
    const keys = SECURITY_HEADERS.map((h) => h.key);
    expect(new Set(keys).size).toBe(keys.length);
  });
});

