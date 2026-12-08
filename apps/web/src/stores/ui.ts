"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";

export type ContrastMode = "normal" | "high";

interface UiState {
  contrast: ContrastMode;
  reducedMotion: boolean;
  sidebarCollapsed: boolean;
  commandPaletteOpen: boolean;
  setContrast(mode: ContrastMode): void;
  toggleContrast(): void;
  setReducedMotion(value: boolean): void;
  toggleSidebar(): void;
  setCommandPalette(open: boolean): void;
}

/**
 * UI preferences (the signed-in user lives in stores/session). Persisted to
 * localStorage, applied to <html> by PreferencesBridge so the CSS in
 * globals.css can react.
 */
export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      contrast: "normal",
      reducedMotion: false,
      sidebarCollapsed: false,
      commandPaletteOpen: false,
      setContrast: (contrast) => set({ contrast }),
      toggleContrast: () => set((s) => ({ contrast: s.contrast === "high" ? "normal" : "high" })),
      setReducedMotion: (reducedMotion) => set({ reducedMotion }),
      toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
      setCommandPalette: (commandPaletteOpen) => set({ commandPaletteOpen }),
    }),
    {
      name: "tracewarden-ui",
      partialize: (s) => ({ contrast: s.contrast, reducedMotion: s.reducedMotion, sidebarCollapsed: s.sidebarCollapsed }),
    },
  ),
);
