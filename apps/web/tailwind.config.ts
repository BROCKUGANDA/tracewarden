import type { Config } from "tailwindcss";
import { spacing, typography } from "@tracewarden/design-system";

/** Tailwind colour backed by an RGB-channel CSS variable (alpha modifiers work). */
const channel = (name: string) => `rgb(var(--tw-${name}) / <alpha-value>)`;

const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        obsidian: {
          950: channel("obsidian-950"),
          900: channel("obsidian-900"),
          850: channel("obsidian-850"),
          800: channel("obsidian-800"),
          700: channel("obsidian-700"),
        },
        signal: channel("signal"),
        intelligence: channel("intelligence"),
        electric: channel("electric"),
        severity: {
          critical: channel("critical"),
          high: channel("high"),
          medium: channel("medium"),
          low: channel("low"),
          verified: channel("verified"),
          neutral: channel("neutral"),
        },
        hairline: "var(--wc-border)",
        foreground: "var(--wc-text-primary)",
        primary: "var(--wc-text-primary)",
      },
      spacing: {
        xs: spacing.xs,
        sm: spacing.sm,
        md: spacing.md,
        lg: spacing.lg,
        xl: spacing.xl,
        "2xl": spacing["2xl"],
        "3xl": spacing["3xl"],
      },
      fontFamily: {
        display: typography.display,
        body: typography.body,
        mono: typography.mono,
      },
      borderColor: {
        DEFAULT: "var(--wc-border)",
      },
      boxShadow: {
        signal: "0 0 0 1px var(--wc-signal-ring)",
      },
      keyframes: {
        "accordion-down": { from: { height: "0" }, to: { height: "var(--radix-accordion-content-height)" } },
        "accordion-up": { from: { height: "var(--radix-accordion-content-height)" }, to: { height: "0" } },
        "fade-in": { from: { opacity: "0" }, to: { opacity: "1" } },
        "pulse-signal": { "0%,100%": { opacity: "1" }, "50%": { opacity: "0.35" } },
      },
      animation: {
        "accordion-down": "accordion-down 0.18s ease-out",
        "accordion-up": "accordion-up 0.18s ease-out",
        "fade-in": "fade-in 0.2s ease-out",
        "pulse-signal": "pulse-signal 2.4s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};

export default config;
