"use client";

import { Moon, Sun } from "lucide-react";
import { cn } from "@/lib/utils";
import { useResolvedTheme } from "@/lib/theme";
import { useUiStore } from "@/stores/ui";

/**
 * One-click appearance toggle between light and dark. The explicit "system"
 * preference stays available on Settings → Appearance.
 */
export function ThemeToggle({ className }: { className?: string }) {
  const theme = useResolvedTheme();
  const setTheme = useUiStore((s) => s.setTheme);
  const next = theme === "dark" ? "light" : "dark";
  return (
    <button
      type="button"
      onClick={() => setTheme(next)}
      aria-label={`Switch to ${next} mode`}
      title={`Switch to ${next} mode`}
      className={cn(
        "inline-flex h-8 w-8 items-center justify-center rounded-md text-muted transition-colors hover:bg-obsidian-800/70 hover:text-[color:var(--wc-text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal",
        className,
      )}
    >
      {theme === "dark" ? <Sun className="h-4 w-4" aria-hidden /> : <Moon className="h-4 w-4" aria-hidden />}
    </button>
  );
}
