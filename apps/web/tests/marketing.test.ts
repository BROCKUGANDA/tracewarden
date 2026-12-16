import { describe, expect, test } from "bun:test";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

/**
 * Public marketing/SEO surface: page components exist, the invest page pins
 * the live testnet identity, and the SEO/AEO files (robots, sitemap, llms.txt)
 * ship with correct, honest content.
 */
const ROOT = join(import.meta.dir, "..");
const APP = join(ROOT, "src", "app");
const PUBLIC = join(ROOT, "public");

describe("public pages", () => {
  test("landing, invest, faq and legal pages exist", () => {
    for (const p of [
      join(APP, "(public)", "page.tsx"),
      join(APP, "(public)", "invest", "page.tsx"),
      join(APP, "(public)", "faq", "page.tsx"),
      join(APP, "(public)", "legal", "privacy", "page.tsx"),
      join(APP, "(public)", "legal", "terms", "page.tsx"),
    ]) {
      expect(existsSync(p)).toBe(true);
    }
  });

  test("no page.tsx remains at the app root (moved into (public))", () => {
    expect(existsSync(join(APP, "page.tsx"))).toBe(false);
  });

  test("invest page pins the chain-verified devnet identity", () => {
    const src = readFileSync(join(APP, "(public)", "invest", "page.tsx"), "utf8");
    expect(src).toContain("netuid 3");
    expect(src).toContain("UID 276");
    expect(src).toContain("5GuRswcCUpJGSvaGQu9hhpBm9HEcJDHzXKJY5Xv4ehQhHKHH");
    // Honest-mode: testnet tokens must be described as valueless, and no
    // unverified testnet NetUID may be asserted.
    expect(src).toMatch(/no monetary value/);
    expect(src).not.toContain("693");
    expect(src).not.toContain("311");
  });

  test("faq page carries FAQPage JSON-LD", () => {
    const src = readFileSync(join(APP, "(public)", "faq", "page.tsx"), "utf8");
    expect(src).toContain("FAQPage");
    expect(src).toContain("application/ld+json");
  });

  test("site shell exposes legal links and the mobile menu is accessible", () => {
    const src = readFileSync(join(ROOT, "src", "components", "marketing", "site-shell.tsx"), "utf8");
    expect(src).toContain("/legal/privacy");
    expect(src).toContain("/legal/terms");
    expect(src).toContain("aria-expanded");
    expect(src).toContain("aria-controls");
    expect(src).toContain("Skip to main content");
  });
});

describe("seo/aeo files", () => {
  test("llms.txt exists and states devnet netuid 3 with valueless-token honesty", () => {
    const txt = readFileSync(join(PUBLIC, "llms.txt"), "utf8");
    expect(txt).toContain("netuid 3");
    expect(txt).not.toContain("netuid 311");
    expect(txt).toContain("no monetary value");
    // The SAMU ERC-20 representation on the Subtensor EVM, with its address.
    expect(txt).toContain("0x4a9b3ac30ce2d7da963010cdb6a2d55e58d14bf7");
    expect(txt).toContain("chain ID **945**");
    expect(txt).toContain("not subnet alpha");
    expect(txt).toContain("-n test");
  });

  test("robots and sitemap routes exist and exclude auth/api paths", () => {
    const robots = readFileSync(join(APP, "robots.ts"), "utf8");
    expect(robots).toContain("/api/");
    expect(robots).toContain("/login");
    const sitemap = readFileSync(join(APP, "sitemap.ts"), "utf8");
    for (const path of ["/", "/invest", "/faq", "/legal/privacy", "/legal/terms"]) {
      expect(sitemap).toContain(`path: "${path}"`);
    }
  });

  test("root layout ships geo/language hints and Organization JSON-LD", () => {
    const src = readFileSync(join(APP, "layout.tsx"), "utf8");
    expect(src).toContain("geo.region");
    expect(src).toContain("content-language");
    expect(src).toContain("application/ld+json");
    expect(src).toContain('"@type": "Organization"');
  });
});
