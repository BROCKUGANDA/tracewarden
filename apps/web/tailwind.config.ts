import type { Config } from "tailwindcss";
import { colors, spacing, typography } from "@tracewarden/design-system";

const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        obsidian: colors.obsidian,
        signal: colors.accent.signalCyan,
        intelligence: colors.accent.intelligenceViolet,
        electric: colors.accent.electricBlue,
        severity: colors.semantic,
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
        DEFAULT: "rgba(167, 180, 200, 0.14)",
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
