// Renders the kabuto brand mark to the app's raster icon set.
//
// The mark's geometry lives in the SamuraiMark component; this script keeps
// a copy of the same SVG shapes so the raster assets cannot drift from it.
// Rasterizes with @resvg/resvg-js (no browser needed).
//
//   bun scripts/render-brand-assets.ts          (from apps/web)
//
// Outputs (square, transparent unless noted):
//   src/app/favicon.ico                 16/32/48 multi-size
//   src/app/apple-icon.png             180 opaque
//   src/app/icon.svg                    the mark at 64
//   public/icons/icon-192.png          PWA "any"
//   public/icons/icon-512.png
//   public/icons/maskable-512.png      full-bleed maskable
//   public/og.png                     1200x630 social card

import { Resvg } from "@resvg/resvg-js";
import { writeFileSync } from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dir, "..");

const KABUTO = `
  <path d="M40.5 13.5 A10.5 10.5 0 0 0 23.5 13.5 A13 13 0 0 1 40.5 13.5 Z" fill="#F6F9FC"/>
  <path d="M32 12 C20.5 12 12.5 21.5 12.5 35 L12.5 39 L51.5 39 L51.5 35 C51.5 21.5 43.5 12 32 12 Z" fill="#F6F9FC"/>
  <path d="M13 33.5 L5.5 27.5 L13 25.5 Z" fill="#F6F9FC"/>
  <path d="M51 33.5 L58.5 27.5 L51 25.5 Z" fill="#F6F9FC"/>
  <rect x="16" y="28" width="32" height="9.5" rx="4.75" fill="#0C1220"/>
  <rect x="20" y="30.6" width="8.2" height="4.3" rx="2.15" fill="#37D9D0"/>
  <rect x="35.8" y="30.6" width="8.2" height="4.3" rx="2.15" fill="#37D9D0"/>
  <rect x="10" y="38.5" width="44" height="5" rx="2.5" fill="#F6F9FC"/>
  <path d="M20 47.5 L32 54 L44 47.5" stroke="#F6F9FC" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round" opacity="0.6"/>
  <path d="M24.5 54.5 L32 58.5 L39.5 54.5" stroke="#F6F9FC" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" opacity="0.35"/>`;

// Simplified for 16px: crest, dome, visor band with one glint, rim.
const KABUTO_SIMPLE = `
  <path d="M40.5 13.5 A10.5 10.5 0 0 0 23.5 13.5 A13 13 0 0 1 40.5 13.5 Z" fill="#F6F9FC"/>
  <path d="M32 12 C20.5 12 12.5 21.5 12.5 35 L12.5 39 L51.5 39 L51.5 35 C51.5 21.5 43.5 12 32 12 Z" fill="#F6F9FC"/>
  <rect x="14" y="28" width="36" height="10" rx="5" fill="#0C1220"/>
  <circle cx="32" cy="33" r="3.4" fill="#37D9D0"/>
  <rect x="10" y="38.5" width="44" height="5.5" rx="2.75" fill="#F6F9FC"/>`;

const coin = (coinId = "coin-bg") => `
  <defs>
    <linearGradient id="${coinId}" x1="32" y1="2" x2="32" y2="62" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="#FF526B"/>
      <stop offset="1" stop-color="#C7366F"/>
    </linearGradient>
  </defs>
  <rect x="2" y="2" width="60" height="60" rx="15" fill="url(#${coinId})"/>`;

const svg = (body: string, size = 64) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="${size}" height="${size}" fill="none">${body}</svg>`;

function render(markup: string, size: number) {
  const png = new Resvg(markup, { fitTo: { mode: "width", value: size } }).render().asPng();
  return Buffer.from(png);
}

// ICO container with PNG-compressed entries (supported by every current browser).
function ico(frames: { size: number; png: Buffer }[]) {
  const header = Buffer.alloc(6);
  header.writeUInt16LE(0, 0);
  header.writeUInt16LE(1, 2);
  header.writeUInt16LE(frames.length, 4);
  const entries = [];
  let offset = 6 + 16 * frames.length;
  for (const { size, png } of frames) {
    const e = Buffer.alloc(16);
    e.writeUInt8(size >= 256 ? 0 : size, 0);
    e.writeUInt8(size >= 256 ? 0 : size, 1);
    e.writeUInt8(0, 2);
    e.writeUInt8(0, 3);
    e.writeUInt16LE(1, 4);
    e.writeUInt16LE(32, 6);
    e.writeUInt32LE(png.length, 8);
    e.writeUInt32LE(offset, 12);
    offset += png.length;
    entries.push(e);
  }
  return Buffer.concat([header, ...entries, ...frames.map((f) => f.png)]);
}

function icon(size: number, { opaque = false } = {}) {
  const bg = opaque
    ? `<rect width="64" height="64" fill="#0C1220"/>`
    : `<rect x="1" y="1" width="62" height="62" rx="14" fill="#0C1220" stroke="#223149"/>`;
  return render(svg(bg + KABUTO), size);
}

const app = path.join(root, "src/app");
const icons = path.join(root, "public/icons");

writeFileSync(
  path.join(app, "favicon.ico"),
  ico([16, 32, 48].map((size) => ({ size, png: render(svg(coin() + KABUTO_SIMPLE), size) }))),
);
writeFileSync(path.join(app, "apple-icon.png"), icon(180, { opaque: true }));
writeFileSync(path.join(app, "icon.svg"), svg(coin() + KABUTO) + "\n");
writeFileSync(path.join(icons, "icon-192.png"), icon(192));
writeFileSync(path.join(icons, "icon-512.png"), icon(512));
writeFileSync(path.join(icons, "maskable-512.png"), icon(512, { opaque: true }));

const og = `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="630" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="#080B12"/>
      <stop offset="1" stop-color="#0C1220"/>
    </linearGradient>
    <radialGradient id="glow" cx="220" cy="330" r="380" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="#37D9D0" stop-opacity="0.18"/>
      <stop offset="1" stop-color="#37D9D0" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="1200" height="630" fill="url(#bg)"/>
  <rect width="1200" height="630" fill="url(#glow)"/>
  <g transform="translate(96,96) scale(2.75)">${coin("mark-bg")}${KABUTO}</g>
  <text x="300" y="236" font-family="Bahnschrift, 'Segoe UI', sans-serif" font-size="108" font-weight="600" fill="#E9F0F7">TRACEWARDEN</text>
  <text x="304" y="290" font-family="'Segoe UI', sans-serif" font-size="34" fill="#37D9D0">Decentralized AI-agent security intelligence</text>
  <text x="96" y="430" font-family="'Segoe UI', sans-serif" font-size="30" fill="#98A9BA">Evidence-grounded analysis, independently verified,</text>
  <text x="96" y="470" font-family="'Segoe UI', sans-serif" font-size="30" fill="#98A9BA">scored on an open Bittensor subnet.</text>
  <rect x="96" y="520" width="1008" height="2" fill="#223149"/>
  <rect x="96" y="548" width="12" height="16" fill="#37D9D0"/>
  <text x="124" y="562" font-family="Consolas, monospace" font-size="24" fill="#98A9BA">Track 1 · Bittensor subnet</text>
  <text x="1104" y="562" text-anchor="end" font-family="Consolas, monospace" font-size="24" fill="#8A75FF">tracewarden.aiazimara.com</text>
</svg>`;
writeFileSync(
  path.join(root, "public/og.png"),
  Buffer.from(new Resvg(og, { fitTo: { mode: "width", value: 1200 } }).render().asPng()),
);

console.log("wrote favicon.ico, apple-icon.png, icon.svg, PWA icons and og.png");
