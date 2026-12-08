import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusDot } from "@/components/ui/badge";
import { INTEGRATIONS, OBSERVATION_WINDOW } from "@/lib/api";

export const metadata = { title: "Integrations" };

export default function IntegrationsPage() {
  const grouped = ["siem", "ticketing", "messaging", "cloud", "agent-framework"] as const;
  return (
    <div>
      <PageHeader eyebrow="Developers" title="Integrations" description="Connect TRACEWARDEN to your existing security and engineering stack. Status reflects the last delivery attempt." />
      <div className="mb-3">
        <SourceLabel source={{ label: "integrations (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>
      {grouped.map((cat) => {
        const items = INTEGRATIONS.filter((i) => i.category === cat);
        if (items.length === 0) return null;
        return (
          <section key={cat} aria-labelledby={`int-${cat}`} className="mb-4">
            <h2 id={`int-${cat}`} className="mb-2 font-display text-[13px] capitalize text-secondary">
              {cat.replace("-", " ")}
            </h2>
            <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
              {items.map((i) => (
                <Card key={i.id}>
                  <CardHeader className="items-center py-2.5">
                    <CardTitle className="text-[13px]">{i.name}</CardTitle>
                    <StatusDot status={i.status} />
                  </CardHeader>
                  <CardContent className="py-2.5 text-[11.5px] text-muted">{i.description}</CardContent>
                </Card>
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
}
