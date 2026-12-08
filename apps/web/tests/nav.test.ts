import { describe, expect, test } from "bun:test";
import { canAccess, NAV, allNavItems, matchNavItem, visibleNav } from "@/lib/nav";
import type { Role } from "@/lib/api";

const ALL_ROLES: Role[] = ["owner", "admin", "analyst", "developer", "viewer"];

describe("navigation permissions", () => {
  test("owner sees every nav item", () => {
    const total = NAV.reduce((a, s) => a + s.items.length, 0);
    const visible = visibleNav("owner").reduce((a, s) => a + s.items.length, 0);
    expect(visible).toBe(total);
  });

  test("viewer sees strictly fewer than owner", () => {
    const viewer = visibleNav("viewer").reduce((a, s) => a + s.items.length, 0);
    const owner = visibleNav("owner").reduce((a, s) => a + s.items.length, 0);
    expect(viewer).toBeLessThan(owner);
  });

  test("privileged items are hidden from viewer", () => {
    const team = allNavItems().find((i) => i.href === "/organization/team");
    expect(team).toBeDefined();
    expect(canAccess("viewer", team!)).toBe(false);
    expect(canAccess("admin", team!)).toBe(true);
  });

  test("every nav href is unique and absolute", () => {
    const hrefs = allNavItems().map((i) => i.href);
    expect(new Set(hrefs).size).toBe(hrefs.length);
    expect(hrefs.every((h) => h.startsWith("/"))).toBe(true);
  });

  test("every role has at least one reachable section", () => {
    for (const role of ALL_ROLES) expect(visibleNav(role).length).toBeGreaterThan(0);
  });
});

describe("matchNavItem", () => {
  test("matches exact and nested paths to the longest item", () => {
    expect(matchNavItem("/overview/command-center")?.item.title).toBe("Command Center");
    expect(matchNavItem("/network/miner-profiles?miner=1")?.item.title).toBe("Miner Profiles");
  });
  test("returns null for unknown paths", () => {
    expect(matchNavItem("/nope")).toBeNull();
  });
});
