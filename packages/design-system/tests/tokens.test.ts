import { describe, expect, test } from "bun:test";
import { colors, toCssVariables } from "../src/index.js";

describe("design tokens", () => {
  test("every token is emitted as a CSS variable", () => {
    const css = toCssVariables();
    expect(css).toContain(`--obsidian-950: ${colors.obsidian[950]};`);
    expect(css).toContain(`--accent-signal-cyan: ${colors.accent.signalCyan};`);
    expect(css).toContain(`--semantic-critical: ${colors.semantic.critical};`);
    expect(css.startsWith(":root {")).toBe(true);
    expect(css.trimEnd().endsWith("}")).toBe(true);
  });

  test("no duplicate custom properties", () => {
    const names = [...toCssVariables().matchAll(/--([a-z0-9-]+):/g)].map((m) => m[1]);
    expect(new Set(names).size).toBe(names.length);
  });
});
