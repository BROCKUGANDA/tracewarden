"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";
import { TooltipProvider } from "@/components/ui/tooltip";
import { useUiStore } from "@/stores/ui";
import { applyTheme, useResolvedTheme } from "@/lib/theme";

/** Applies persisted preferences to <html> so CSS can react to them. */
function PreferencesBridge() {
  const contrast = useUiStore((s) => s.contrast);
  const reducedMotion = useUiStore((s) => s.reducedMotion);
  const theme = useResolvedTheme();

  useEffect(() => {
    const root = document.documentElement;
    root.dataset.contrast = contrast;
    applyTheme(theme);
  }, [contrast, reducedMotion, theme]);

  useEffect(() => {
    const root = document.documentElement;
    if (reducedMotion) root.dataset.reducedMotion = "true";
    else delete root.dataset.reducedMotion;
  }, [reducedMotion]);

  return null;
}

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { staleTime: 30_000, refetchOnWindowFocus: false, retry: 1 },
        },
      }),
  );
  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider delayDuration={200}>
        <PreferencesBridge />
        {children}
      </TooltipProvider>
    </QueryClientProvider>
  );
}
