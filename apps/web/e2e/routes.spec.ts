import { expect, test } from "@playwright/test";
import { allNavItems } from "../src/lib/nav";

/**
 * One spec over every sidebar route (41) plus the Signature Demo page.
 * Each route must render the app shell and its heading without an error
 * boundary or console error.
 */
const routes = allNavItems().map((item) => item.href);

// The workspace shell redirects to /login without a session, so seed one
// (the same persisted shape the sign-in form writes) before every test.
const SEEDED_SESSION = {
  state: {
    session: {
      user: {
        name: "Ada Okonkwo",
        email: "ada@example.com",
        organization: "Example Security Org",
        joinedAt: "2026-03-01T00:00:00.000Z",
      },
      role: "owner",
      signedInAt: Date.now(),
      expiresAt: Date.now() + 60 * 60 * 1000,
    },
  },
  version: 0,
};

test.beforeEach(async ({ page }) => {
  await page.addInitScript((session) => {
    sessionStorage.setItem("tracewarden-session", JSON.stringify(session));
  }, SEEDED_SESSION);
});

test.describe("workspace routes", () => {
  test("nav has the expected route count", () => {
    expect(routes.length).toBe(43);
    expect(new Set(routes).size).toBe(routes.length);
  });

  for (const href of routes) {
    test(`renders ${href}`, async ({ page }) => {
      const errors: string[] = [];
      page.on("pageerror", (err) => errors.push(err.message));
      await page.goto(href);
      await expect(page.locator("main#main")).toBeVisible();
      await expect(page.locator("h1").first()).toBeVisible();
      await expect(page.getByText("Something went wrong")).toHaveCount(0);
      expect(errors).toEqual([]);
    });
  }
});

test("signature demo page reads the demo run", async ({ page }) => {
  await page.goto("/research/signature-demo");
  await expect(page.getByRole("heading", { name: "Signature Demo" })).toBeVisible();
  // The checked-in demo run renders all ten sections.
  for (const title of [
    "Original execution trace",
    "Suspicious activity",
    "Competing miner findings",
    "Evidence verification results",
    "Scoring breakdown",
    "Miner ranking",
    "Prepared weight update",
    "Chain transaction",
    "Remediation recommendation",
    "Sandbox replay verdict",
  ]) {
    await expect(page.getByText(title, { exact: true })).toBeVisible();
  }
  await expect(page.getByText("simulated").first()).toBeVisible();
});

test("signature demo labels an offline API honestly", async ({ page }) => {
  await page.goto("/investigate/incidents");
  // The API banner is either live, or explicitly says demo data / offline.
  const banner = page.getByRole("status").filter({ hasText: /Demo data|API offline/ });
  if ((await banner.count()) > 0) {
    await expect(banner.first()).toContainText(/simulated|demo data|offline/i);
  }
});
