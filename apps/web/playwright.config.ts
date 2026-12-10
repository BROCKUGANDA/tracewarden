import { defineConfig, devices } from "@playwright/test";
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

const bunCandidates = [
  process.env.BUN_INSTALL
    ? join(process.env.BUN_INSTALL, "bin", process.platform === "win32" ? "bun.exe" : "bun")
    : null,
  join(homedir(), ".bun", "bin", process.platform === "win32" ? "bun.exe" : "bun"),
  process.execPath.toLowerCase().includes("bun") ? process.execPath : null,
];
const bunExecutable =
  bunCandidates.find((candidate): candidate is string =>
    Boolean(candidate && candidate.includes("/") && existsSync(candidate))
  ) ??
  bunCandidates.find((candidate): candidate is string =>
    Boolean(candidate && candidate.includes("\\") && existsSync(candidate))
  ) ??
  "bun";
const webServerCommand =
  `"${bunExecutable}" run build && "${bunExecutable}" x next start -p 3100`;

/**
 * Level-1 browser E2E for the TRACEWARDEN web app.
 *
 * Runs against the production build (fast, deterministic pages):
 *   bunx playwright test
 * The webServer entry builds and starts the app on port 3100 automatically.
 *
 * Browsers: `bunx playwright install chromium` once. If browsers cannot be
 * installed in an environment, run `bun run test:routes` instead: it checks
 * every nav route has a page file, statically, without a browser.
 */
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  ...(process.env.CI ? { workers: 2 } : {}),
  reporter: [["list"]],
  timeout: 30_000,
  use: {
    baseURL: "http://127.0.0.1:3100",
    trace: "retain-on-failure",
    ...devices["Desktop Chrome"],
  },
  webServer: {
    command: webServerCommand,
    url: "http://127.0.0.1:3100",
    reuseExistingServer: !process.env.CI,
    timeout: 300_000,
  },
});
