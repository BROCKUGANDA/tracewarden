// Rasterize the Samurai mark + OG card with the bundled Playwright Chromium.
// Run from apps/web:  bun ../../scripts/tmp/raster-samurai.mjs
import { chromium } from "../../apps/web/node_modules/@playwright/test/index.mjs";
import { pathToFileURL } from "node:url";
import path from "node:path";

const html = pathToFileURL(path.resolve("scripts/tmp/samurai-assets.html")).href;
const out = (n) => path.resolve("scripts/tmp", n);

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
await page.goto(html);
await page.waitForFunction(() => document.title === "ready");
await page.evaluate(() => document.fonts.ready);

const targets = [
  ["#s16", "samurai-16.png", 16],
  ["#s32", "samurai-32.png", 32],
  ["#s48", "samurai-48.png", 48],
  ["#s180", "samurai-180.png", 180],
  ["#s192", "samurai-192.png", 192],
  ["#s512", "samurai-512.png", 512],
  ["#s512m", "samurai-maskable-512.png", 512],
  ["#og", "samurai-og.png", null],
];
for (const [sel, name, size] of targets) {
  const el = page.locator(sel);
  if (size) {
    await el.screenshot({ path: out(name), omitBackground: true, scale: "device" });
  } else {
    await el.screenshot({ path: out(name) });
  }
  console.log("wrote", name);
}
await browser.close();
