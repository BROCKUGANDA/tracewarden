import { expect, test } from "@playwright/test";

const SEEDED_SESSION = {
  state: {
    session: {
      tenantId: "tenant-e2e",
      organizationSlug: "example-security-org",
      organizationName: "Example Security Org",
      userId: "user-e2e",
      userEmail: "ada@example.com",
      role: "owner",
      signedInAt: Date.now(),
      expiresAt: Date.now() + 60 * 60 * 1000,
      scopes: ["traces:read", "traces:write"],
      user: {
        name: "Ada Okonkwo",
        email: "ada@example.com",
        organization: "Example Security Org",
        joinedAt: "2026-03-01T00:00:00.000Z",
      },
    },
  },
  version: 0,
};

async function seedSession(page: import("@playwright/test").Page) {
  await page.goto("/login");
  await page.evaluate((session) => {
    sessionStorage.setItem("tracewarden-session", JSON.stringify(session));
  }, SEEDED_SESSION);
}

/**
 * The local session lifecycle: demo sign-in, account menu, sign-out, and the
 * guard that refuses workspace pages without a session.
 */
test.describe("local session", () => {
  test("open the account menu, sign out", async ({ page }) => {
    await seedSession(page);
    await page.goto("/overview/command-center");
    await expect(page).toHaveURL(/\/overview\/command-center/);
    await expect(page.locator("main#main")).toBeVisible();

    await page.getByRole("button", { name: "Account menu" }).click();
    await page.getByRole("menuitem", { name: "Sign out" }).click();
    await expect(page).toHaveURL(/\/login/);
    await expect(page.getByRole("heading", { name: "Sign in to TRACEWARDEN" })).toBeVisible();
  });

  test("a workspace URL without a session redirects to /login", async ({ page }) => {
    await page.goto("/overview/command-center");
    await expect(page).toHaveURL(/\/login/);
  });

  test("the profile page saves edits into the session", async ({ page }) => {
    await seedSession(page);
    await page.goto("/settings/profile");
    const name = page.getByLabel("Full name");
    await name.fill("Ada Q. Okonkwo");
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(page.getByRole("status")).toContainText("Saved");
    await page.reload();
    await expect(page.getByLabel("Full name")).toHaveValue("Ada Q. Okonkwo");
  });
});
