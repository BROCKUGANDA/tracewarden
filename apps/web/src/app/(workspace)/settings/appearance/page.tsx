"use client";

import { PageHeader } from "@/components/data/page-header";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Switch } from "@/components/ui/switch";
import { useUiStore } from "@/stores/ui";
import { cn } from "@/lib/utils";

export default function AppearancePage() {
  const contrast = useUiStore((s) => s.contrast);
  const toggleContrast = useUiStore((s) => s.toggleContrast);
  const reducedMotion = useUiStore((s) => s.reducedMotion);
  const setReducedMotion = useUiStore((s) => s.setReducedMotion);

  return (
    <div>
      <PageHeader eyebrow="Settings" title="Appearance" description="Display preferences. OBSIDIAN SIGNAL is the only theme; contrast and motion are adjustable for accessibility." />
      <div className="grid max-w-3xl gap-3">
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
              <CardTitle>Theme</CardTitle>
              <CardDescription>OBSIDIAN SIGNAL · obsidian surfaces, signal cyan and intelligence violet accents.</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="flex gap-2">
            {[
              ["#080B12", "obsidian-950"],
              ["#0C1220", "obsidian-900"],
              ["#37D9D0", "signal"],
              ["#8A75FF", "intelligence"],
              ["#FF526B", "critical"],
            ].map(([hex, name]) => (
              <div key={name} className="flex flex-col items-center gap-1">
                <span className="h-10 w-10 rounded-md border border-hairline" style={{ backgroundColor: hex }} aria-hidden />
                <span className="font-mono text-[9.5px] text-muted">{name}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
