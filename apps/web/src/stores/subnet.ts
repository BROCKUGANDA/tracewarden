"use client";

import { create } from "zustand";

interface SelectedNodeState {
  selectedNodeId: string | null;
  select(nodeId: string | null): void;
}

/** Shared selection between the 3D subnet graph and its detail panel. */
export const useSelectedNode = create<SelectedNodeState>((set) => ({
  selectedNodeId: null,
  select: (selectedNodeId) => set({ selectedNodeId }),
}));
