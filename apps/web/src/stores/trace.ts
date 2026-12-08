"use client";

import { create } from "zustand";

interface TraceFilters {
  query: string;
  severity: string | null;
  sourceSystem: string | null;
  selectedEventId: string | null;
  setQuery(query: string): void;
  setSeverity(severity: string | null): void;
  setSourceSystem(source: string | null): void;
  selectEvent(eventId: string | null): void;
}

/** Trace Explorer filter/selection state, shared across its panels. */
export const useTraceFilters = create<TraceFilters>((set) => ({
  query: "",
  severity: null,
  sourceSystem: null,
  selectedEventId: null,
  setQuery: (query) => set({ query }),
  setSeverity: (severity) => set({ severity }),
  setSourceSystem: (sourceSystem) => set({ sourceSystem }),
  selectEvent: (selectedEventId) => set({ selectedEventId }),
}));
