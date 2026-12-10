import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });
const plain = new Intl.NumberFormat("en-US");
const pct = new Intl.NumberFormat("en-US", { style: "percent", maximumFractionDigits: 1 });
const pct2 = new Intl.NumberFormat("en-US", { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function formatNumber(value: number, format: "int" | "percent" | "ms" | "score" | "tao" | "alpha" | "usd" | "rate"): string {
  switch (format) {
    case "int":
      return value >= 10_000 ? compact.format(value) : plain.format(value);
    case "percent":
      return value < 0.01 ? pct2.format(value) : pct.format(value);
    case "ms":
      return `${plain.format(value)} ms`;
    case "score":
      return value.toFixed(3);
    case "tao":
      return `${value.toLocaleString("en-US", { maximumFractionDigits: 4 })} τ`;
    case "alpha":
      return `${value.toLocaleString("en-US", { maximumFractionDigits: 2 })} α`;
    case "usd":
      return `$${value.toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
    case "rate":
      return value.toFixed(4);
  }
}

export function formatDelta(value: number | null): string {
  if (value === null) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toLocaleString("en-US", { maximumFractionDigits: 3 })}`;
}

export function shortKey(key: string, head = 6, tail = 4): string {
  if (key.length <= head + tail + 1) return key;
  return `${key.slice(0, head)}…${key.slice(-tail)}`;
}

export function relativeTime(iso: string, now = Date.now()): string {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return iso;
  const diff = Math.max(0, now - t);
  const min = Math.round(diff / 60_000);
  if (min < 1) return "just now";
  if (min < 60) return `${min}m ago`;
  const h = Math.round(min / 60);
  if (h < 24) return `${h}h ago`;
  const d = Math.round(h / 24);
  return `${d}d ago`;
}

export function utcStamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? "—"
    : `${d.toISOString().slice(0, 10)} ${d.toISOString().slice(11, 19)}Z`;
}

export function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}
