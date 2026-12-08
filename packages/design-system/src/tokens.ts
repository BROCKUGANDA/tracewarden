/**
 * OBSIDIAN SIGNAL design tokens. Single source of truth: tokens.css is
 * generated from these values (see `toCssVariables`).
 */
export const colors = {
  obsidian: {
    950: "#080B12",
    900: "#0C1220",
    850: "#111A29",
    800: "#172234",
    700: "#223149",
  },
  accent: {
    signalCyan: "#37D9D0",
    intelligenceViolet: "#8A75FF",
    electricBlue: "#5798FF",
  },
  semantic: {
    critical: "#FF526B",
    high: "#FF8B62",
    medium: "#F1BD59",
    low: "#64B7E8",
    verified: "#55D6A2",
    neutral: "#A7B4C8",
  },
} as const;

export const typography = {
  display: '"Space Grotesk", sans-serif',
  body: '"Inter", sans-serif',
  mono: '"JetBrains Mono", monospace',
} as const;

export const fontScale = {
  display: "3rem",
  h1: "2rem",
  h2: "1.5rem",
  h3: "1.25rem",
  body: "0.9375rem",
  label: "0.8125rem",
  meta: "0.75rem",
  mono: "0.8125rem",
} as const;

export const surfaces = {
  base: "var(--obsidian-950)",
  elevated: "var(--obsidian-900)",
  overlay: "var(--obsidian-850)",
} as const;

export const spacing = {
  xs: "4px",
  sm: "8px",
  md: "12px",
  lg: "16px",
  xl: "24px",
  "2xl": "32px",
  "3xl": "48px",
} as const;

export type ColorToken =
  | `obsidian-${keyof typeof colors.obsidian}`
  | `accent-${keyof typeof colors.accent}`
  | `semantic-${keyof typeof colors.semantic}`;

function kebab(s: string): string {
  return s.replace(/([a-z0-9])([A-Z])/g, "$1-$2").toLowerCase();
}

/** Emit the token set as CSS custom properties. */
export function toCssVariables(): string {
  const lines: string[] = [":root {"];
  for (const [group, entries] of Object.entries(colors)) {
    for (const [name, value] of Object.entries(entries)) {
      const key = group === "obsidian" ? `obsidian-${name}` : group === "accent" ? `accent-${kebab(name)}` : `semantic-${kebab(name)}`;
      lines.push(`  --${key}: ${value};`);
    }
  }
  lines.push(`  --font-display: ${typography.display};`);
  lines.push(`  --font-body: ${typography.body};`);
  lines.push(`  --font-mono: ${typography.mono};`);
  for (const [k, v] of Object.entries(spacing)) lines.push(`  --space-${k}: ${v};`);
  lines.push("}");
  return lines.join("\n");
}
