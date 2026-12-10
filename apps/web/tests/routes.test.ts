import { describe, expect, test } from "bun:test";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { allNavItems } from "@/lib/nav";

/**
 * Static route check: every nav href resolves to a page.tsx (or a dynamic
 * segment) under app/(workspace). This is the browserless fallback for the
 * Playwright spec in e2e/routes.spec.ts.
 */
const APP = join(import.meta.dir, "..", "src", "app", "(workspace)");

function pageExists(href: string): boolean {
  const segments = href.split("/").filter(Boolean);
  const dir = join(APP, ...segments);
  if (existsSync(join(dir, "page.tsx"))) return true;
  // A dynamic segment like [id] also satisfies a static href prefix.
  const parent = join(APP, ...segments.slice(0, -1));
  return existsSync(parent) && existsSync(join(parent, `[${segments.at(-1)}]`, "page.tsx"));
}

describe("route coverage", () => {
  test("the nav tree has 43 unique routes", () => {
    const hrefs = allNavItems().map((i) => i.href);
    expect(hrefs.length).toBe(43);
    expect(new Set(hrefs).size).toBe(hrefs.length);
  });

  test("every nav route has a page component", () => {
    const missing = allNavItems().map((i) => i.href).filter((href) => !pageExists(href));
    expect(missing).toEqual([]);
  });

  test("the signature demo route is in the research section", () => {
    expect(allNavItems().some((i) => i.href === "/research/signature-demo")).toBe(true);
  });
});
