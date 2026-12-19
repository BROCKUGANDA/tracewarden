"use client";

import { useEffect, useState } from "react";
import { useUiStore, type ThemeMode } from "@/stores/ui";

export type ResolvedTheme = "dark" | "light";

export function getSystemTheme(): ResolvedTheme {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return "dark";
  return window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

export function resolveTheme(mode: ThemeMode, system: ResolvedTheme = getSystemTheme()): ResolvedTheme {
  return mode === "system" ? system : mode;
}

/** Apply the resolved theme to <html>: data-theme drives CSS tokens. */
export function applyTheme(theme: ResolvedTheme): void {
  const root = document.documentElement;
  root.dataset.theme = theme;
  root.classList.toggle("dark", theme === "dark");
  root.style.colorScheme = theme;
}

/**
 * Resolve the user's theme preference (dark, light, or system) into the
 * concrete theme currently on screen, reacting to OS appearance changes.
 */
export function useResolvedTheme(): ResolvedTheme {
  const mode = useUiStore((s) => s.theme);
  const [system, setSystem] = useState<ResolvedTheme>(() => {
    if (typeof document !== "undefined") {
      const attr = document.documentElement.dataset.theme;
      if (attr === "light" || attr === "dark") return attr;
    }
    return "dark";
  });

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(prefers-color-scheme: light)");
    const update = () => setSystem(mq.matches ? "light" : "dark");
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);

  if (mode === "system") return system;
  return mode;
}
