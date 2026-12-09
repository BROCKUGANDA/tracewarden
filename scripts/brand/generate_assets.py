"""Generate TRACEWARDEN icon and social assets from the brand mark.

Everything derives from apps/web/src/app/icon.svg (the same mark the app
renders), so the favicon set cannot drift from the product icon.

Outputs:
  apps/web/src/app/favicon.ico       16/32/48 multi-size favicon
  apps/web/src/app/apple-icon.png    180x180 opaque home-screen icon
  apps/web/src/app/opengraph-image.png  1200x630 link preview
  apps/web/public/icons/icon-192.png     PWA "any" icon
  apps/web/public/icons/icon-512.png
  apps/web/public/icons/maskable-512.png full-bleed maskable icon

Requires: pip install cairosvg pillow. Run from the repository root:
  python scripts/brand/generate_assets.py
"""

from __future__ import annotations

import io
from pathlib import Path

import cairosvg
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
ICON_SVG = ROOT / "apps" / "web" / "src" / "app" / "icon.svg"
APP_DIR = ROOT / "apps" / "web" / "src" / "app"
PUBLIC_ICONS = ROOT / "apps" / "web" / "public" / "icons"

OBSIDIAN_950 = "#080B12"
OBSIDIAN_900 = "#0C1220"
OBSIDIAN_800 = "#172234"
HAIRLINE = "#223149"
SIGNAL = "#37D9D0"
VIOLET = "#8A75FF"
TEXT = "#E9F0F7"
MUTED = "#98A9BA"

# At 16px the full mark collapses; the kabuto silhouette (crest, dome, visor
# band with one lens glint, rim) survives. Used for favicon sizes only.
SIMPLE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">
  <path d="M40.5 13.5 A10.5 10.5 0 0 0 23.5 13.5 A13 13 0 0 1 40.5 13.5 Z" fill="#F6F9FC"/>
  <path d="M32 12 C20.5 12 12.5 21.5 12.5 35 L12.5 39 L51.5 39 L51.5 35 C51.5 21.5 43.5 12 32 12 Z" fill="#F6F9FC"/>
  <rect x="14" y="28" width="36" height="10" rx="5" fill="#0C1220"/>
  <circle cx="32" cy="33" r="3.4" fill="#37D9D0"/>
  <rect x="10" y="38.5" width="44" height="5.5" rx="2.75" fill="#F6F9FC"/>
</svg>"""

FONT_DISPLAY = "C:/Windows/Fonts/bahnschrift.ttf"
FONT_BOLD = "C:/Windows/Fonts/segoeuib.ttf"
FONT_MONO = "C:/Windows/Fonts/consola.ttf"


def rasterize(svg: str, px: int) -> Image.Image:
    png = cairosvg.svg2png(bytestring=svg.encode(), output_width=px, output_height=px)
    return Image.open(io.BytesIO(png)).convert("RGBA")


def icon_tile(size: int, mark_ratio: float, *, opaque: bool, radius_ratio: float = 0.22) -> Image.Image:
    """The mark on an obsidian rounded square, scaled to `mark_ratio` of size."""
    scale = 4  # supersample for crisp edges
    s = size * scale
    tile = Image.new("RGBA", (s, s), (0, 0, 0, 0) if not opaque else OBSIDIAN_900)
    draw = ImageDraw.Draw(tile)
    radius = int(s * radius_ratio)
    draw.rounded_rectangle((0, 0, s - 1, s - 1), radius=radius, fill=OBSIDIAN_900, outline=HAIRLINE, width=max(1, s // 128))
    mark_px = int(s * mark_ratio)
    mark = rasterize(ICON_SVG.read_text(encoding="utf-8"), mark_px)
    off = (s - mark_px) // 2
    tile.alpha_composite(mark, (off, off))
    return tile.resize((size, size), Image.LANCZOS)


def favicon_frame(size: int) -> Image.Image:
    scale = 4
    s = size * scale
    tile = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle((0, 0, s - 1, s - 1), radius=int(s * 0.22), fill=OBSIDIAN_900, outline=SIGNAL if size <= 32 else HAIRLINE, width=max(1, s // 24 if size <= 32 else s // 128))
    mark_px = int(s * (0.84 if size <= 32 else 0.8))
    mark = rasterize(SIMPLE_SVG, mark_px)
    off = (s - mark_px) // 2
    tile.alpha_composite(mark, (off, off))
    return tile.resize((size, size), Image.LANCZOS)


def opengraph() -> Image.Image:
    w, h = 1200, 630
    img = Image.new("RGB", (w, h), OBSIDIAN_950)
    px = img.load()
    top, bottom = (8, 11, 18), (12, 18, 32)
    for y in range(h):  # vertical obsidian gradient
        t = y / (h - 1)
        row = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(w):
            px[x, y] = row
    draw = ImageDraw.Draw(img, "RGBA")
    for x in range(0, w, 48):  # architectural grid
        draw.line((x, 0, x, h), fill=(34, 49, 73, 60))
    for y in range(0, h, 48):
        draw.line((0, y, w, y), fill=(34, 49, 73, 60))

    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((40, 120, 640, 560), fill=(55, 217, 208, 26))
    img.paste(Image.alpha_composite(img.convert("RGBA"), glow.filter(ImageFilter.GaussianBlur(120))).convert("RGB"), (0, 0))

    draw = ImageDraw.Draw(img, "RGBA")
    mark = rasterize(ICON_SVG.read_text(encoding="utf-8"), 176)
    img.paste(mark, (96, 96), mark)

    display = ImageFont.truetype(FONT_DISPLAY, 108)
    sub = ImageFont.truetype(FONT_BOLD, 34)
    mono = ImageFont.truetype(FONT_MONO, 24)
    body = ImageFont.truetype(FONT_BOLD, 30)

    draw.text((300, 128), "TRACEWARDEN", font=display, fill=TEXT)
    draw.text((304, 258), "Decentralized AI-agent security intelligence", font=sub, fill=SIGNAL)
    draw.text((96, 380), "Evidence-grounded analysis, independently verified,", font=body, fill=MUTED)
    draw.text((96, 420), "scored on an open Bittensor subnet.", font=body, fill=MUTED)

    draw.line((96, 500, 1104, 500), fill=(34, 49, 73, 255), width=2)
    draw.rectangle((96, 528, 108, 544), fill=SIGNAL)
    draw.text((124, 528), "Track 1 · Bittensor subnet", font=mono, fill=MUTED)
    domain = "tracewarden.aiazimara.com"
    tw = draw.textlength(domain, font=mono)
    draw.text((1104 - tw, 528), domain, font=mono, fill=VIOLET)
    return img


def main() -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_ICONS.mkdir(parents=True, exist_ok=True)

    frames = [favicon_frame(s) for s in (16, 32, 48)]
    frames[-1].save(APP_DIR / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)], append_images=frames[:-1])

    icon_tile(180, 0.72, opaque=True, radius_ratio=0.0).save(APP_DIR / "apple-icon.png")
    opengraph().save(APP_DIR / "opengraph-image.png", optimize=True)
    icon_tile(192, 0.72, opaque=False).save(PUBLIC_ICONS / "icon-192.png")
    icon_tile(512, 0.72, opaque=False).save(PUBLIC_ICONS / "icon-512.png")
    icon_tile(512, 0.58, opaque=True, radius_ratio=0.0).save(PUBLIC_ICONS / "maskable-512.png")

    for p in [
        APP_DIR / "favicon.ico",
        APP_DIR / "apple-icon.png",
        APP_DIR / "opengraph-image.png",
        PUBLIC_ICONS / "icon-192.png",
        PUBLIC_ICONS / "icon-512.png",
        PUBLIC_ICONS / "maskable-512.png",
    ]:
        print(f"wrote {p.relative_to(ROOT)} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
