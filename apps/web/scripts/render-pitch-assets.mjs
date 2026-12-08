// Renders docs/pitch-video/svg/*.svg to PNG via Chromium so text stays exact.
import { chromium } from "@playwright/test";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";

const webDir = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const svgDir = path.resolve(webDir, "../../docs/pitch-video/svg");
const pngDir = path.resolve(webDir, "../../docs/pitch-video/png");

const targets = [
  { file: "title-card.svg", w: 1920, h: 1080, scale: 1 },
  { file: "end-card.svg", w: 1920, h: 1080, scale: 1 },
  { file: "backplate-grid.svg", w: 1920, h: 1080, scale: 1 },
  { file: "backplate-glow.svg", w: 1920, h: 1080, scale: 1 },
  { file: "diagram-pipeline.svg", w: 1920, h: 1080, scale: 1 },
  { file: "diagram-problem.svg", w: 1920, h: 1080, scale: 1 },
  { file: "diagram-scoring.svg", w: 1920, h: 1080, scale: 1 },
  { file: "logo-signal.svg", w: 512, h: 512, scale: 2, transparent: true },
  { file: "logo-mono-light.svg", w: 512, h: 512, scale: 2, transparent: true },
  { file: "logo-mono-dark.svg", w: 512, h: 512, scale: 2, transparent: true },
  { file: "logo-lockup.svg", w: 720, h: 160, scale: 2, transparent: true },
];

const browser = await chromium.launch();
for (const t of targets) {
  const page = await browser.newPage({
    viewport: { width: t.w, height: t.h },
    deviceScaleFactor: t.scale,
  });
  await page.goto(pathToFileURL(path.join(svgDir, t.file)).href);
  const out = path.join(pngDir, t.file.replace(/\.svg$/, ".png"));
  await page.screenshot({ path: out, omitBackground: Boolean(t.transparent) });
  await page.close();
  console.log(`rendered ${out}`);
}
await browser.close();
