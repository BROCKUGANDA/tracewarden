"use client";

import { Monitor, Moon, Sun } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Switch } from "@/components/ui/switch";
import { useUiStore, type ThemeMode } from "@/stores/ui";
import { cn } from "@/lib/utils";

const THEME_OPTIONS: { value: ThemeMode; label: string; description: string; icon: typeof Sun }[] = [
  { value: "dark", label: "Dark", description: "OBSIDIAN SIGNAL", icon: Moon },
  { value: "light", label: "Light", description: "High-contrast daylight surfaces", icon: Sun },
  { value: "system", label: "System", description: "Follow your OS preference", icon: Monitor },
];

export default function AppearancePage() {
  const theme = useUiStore((s) => s.theme);
  const setTheme = useUiStore((s) => s.setTheme);
  const contrast = useUiStore((s) => s.contrast);
  const toggleContrast = useUiStore((s) => s.toggleContrast);
  const reducedMotion = useUiStore((s) => s.reducedMotion);
  const setReducedMotion = useUiStore((s) => s.setReducedMotion);

  return (
    <div>
      <PageHeader
        eyebrow="Settings"
        title="Appearance"
        description="Display preferences. Choose light or dark mode, or follow your system setting; contrast and motion remain adjustable for accessibility."
      />
      <div className="grid max-w-3xl gap-3">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Theme</CardTitle>
              <CardDescription>
                Light mode switches to day surfaces with darker accents so text, borders and charts stay legible.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <div className="grid gap-2 sm:grid-cols-3" role="radiogroup" aria-label="Theme">
              {THEME_OPTIONS.map((option) => {
                const Icon = option.icon;
                const active = theme === option.value;
                return (
                  <button
                    key={option.value}
                    type="button"
                    role="radio"
                    aria-checked={active}
                    onClick={() => setTheme(option.value)}
                    className={cn(
                      "flex items-center gap-2.5 rounded-md border px-3 py-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal",
                      active
                        ? "border-signal/60 bg-signal/10 text-[color:var(--wc-text-primary)]"
                        : "border-hairline text-secondary hover:border-signal/30 hover:bg-obsidian-800/50 hover:text-[color:var(--wc-text-primary)]",
                    )}
                  >
                    <span
                      aria-hidden
                      className={cn(
                        "grid h-8 w-8 shrink-0 place-items-center rounded-md border",
                        active ? "border-signal/40 bg-signal/10 text-signal" : "border-hairline text-muted",
                      )}
                    >
                      <Icon className="h-4 w-4" />
                    </span>
                    <span className="min-w-0">
                      <span className="block text-[13px] font-medium">{option.label}</span>
                      <span className="block text-[10.5px] leading-tight text-muted">{option.description}</span>
                    </span>
                  </button>
                );
              })}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>High contrast</CardTitle>
              <CardDescription>Raises text and border contrast to meet WCAG AAA for body text.</CardDescription>
            </div>
            <Switch checked={contrast === "high"} onCheckedChange={toggleContrast} aria-label="Toggle high contrast" />
          </CardHeader>
          <CardContent>
            <div className={cn("rounded-md border border-hairline p-3", contrast === "high" && "border-[color:var(--wc-border)]")}>
              <p className="text-[13px]">The quick brown agent flags a suspicious tool call.</p>
              <p className="text-[11px] text-muted">Muted text sample · 0123456789 · τ α</p>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Reduce motion</CardTitle>
              <CardDescription>Disables auto-rotation in the 3D subnet view and chart animation. Also honors your OS setting via prefers-reduced-motion.</CardDescription>
            </div>
            <Switch checked={reducedMotion} onCheckedChange={setReducedMotion} aria-label="Toggle reduced motion" />
          </CardHeader>
        </Card>
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Palette</CardTitle>
              <CardDescription>
                OBSIDIAN SIGNAL adapts between dark and light surfaces. Accent and severity tokens stay in
                family while meeting contrast requirements on either background.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {[
              ["var(--obsidian-950)", "surface"],
              ["var(--obsidian-900)", "panel"],
              ["var(--accent-signal-cyan)", "signal"],
              ["var(--accent-intelligence-violet)", "intelligence"],
              ["var(--semantic-critical)", "critical"],
              ["var(--semantic-verified)", "verified"],
            ].map(([color, name]) => (
              <div key={name} className="flex flex-col items-center gap-1">
                <span className="h-10 w-10 rounded-md border border-hairline" style={{ backgroundColor: color }} aria-hidden />
                <span className="font-mono text-[9.5px] text-muted">{name}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
