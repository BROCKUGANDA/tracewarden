import { expect, test } from "@playwright/test";

/**
 * The local session lifecycle: demo sign-in, account menu, sign-out, and the
 * guard that refuses workspace pages without a session.
 */
test.describe("local session", () => {
  test("sign in, open the account menu, sign out", async ({ page }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: /Enter the workspace as/ }).click();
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
    await page.goto("/login");
    await page.getByRole("button", { name: /Enter the workspace as/ }).click();
    await page.goto("/settings/profile");
    const name = page.getByLabel("Full name");
    await name.fill("Ada Q. Okonkwo");
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(page.getByRole("status")).toContainText("Saved");
    await page.reload();
    await expect(page.getByLabel("Full name")).toHaveValue("Ada Q. Okonkwo");
  });
});
