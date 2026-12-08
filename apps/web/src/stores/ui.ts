"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { Role } from "@/lib/api";

export type ContrastMode = "normal" | "high";

interface UiState {
  role: Role;
  contrast: ContrastMode;
  reducedMotion: boolean;
  sidebarCollapsed: boolean;
  commandPaletteOpen: boolean;
  setRole(role: Role): void;
  setContrast(mode: ContrastMode): void;
  toggleContrast(): void;
  setReducedMotion(value: boolean): void;
  toggleSidebar(): void;
  setCommandPalette(open: boolean): void;
}

/**
 * UI preferences. Persisted to localStorage, applied to <html> by
 * PreferencesBridge so the CSS in globals.css can react.
 */
export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      role: "owner",
      contrast: "normal",
      reducedMotion: false,
      sidebarCollapsed: false,
      commandPaletteOpen: false,
      setRole: (role) => set({ role }),
      setContrast: (contrast) => set({ contrast }),
      toggleContrast: () => set((s) => ({ contrast: s.contrast === "high" ? "normal" : "high" })),
      setReducedMotion: (reducedMotion) => set({ reducedMotion }),
      toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
      setCommandPalette: (commandPaletteOpen) => set({ commandPaletteOpen }),
    }),
    {
      name: "tracewarden-ui",
      partialize: (s) => ({ role: s.role, contrast: s.contrast, reducedMotion: s.reducedMotion, sidebarCollapsed: s.sidebarCollapsed }),
    },
  ),
);
