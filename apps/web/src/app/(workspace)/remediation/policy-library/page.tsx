import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { StatusDot } from "@/components/ui/badge";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { POLICIES, OBSERVATION_WINDOW } from "@/lib/api";
import { utcStamp } from "@/lib/utils";

export const metadata = { title: "Policy Library" };

export default function PolicyLibraryPage() {
  return (
    <div>
      <PageHeader eyebrow="Remediation" title="Policy Library" description="Versioned policies enforced by the tool gateway, agent runtime and remediation service. Each policy is scoped and auditable." />
      <div className="mb-3">
        <SourceLabel source={{ label: "policies (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>

      <div className="grid gap-3 lg:grid-cols-2">
        {POLICIES.map((p) => (
          <Card key={p.id}>
            <CardHeader>
              <div>
                <CardTitle className="text-[14px]">{p.name}</CardTitle>
                <CardDescription>
                  <span className="font-mono">{p.id}</span> · v{p.version} · scope {p.scope}
                </CardDescription>
              </div>
              <StatusDot status={p.status} />
            </CardHeader>
            <CardContent className="space-y-1.5">
              <p className="text-[11.5px] text-muted">{p.description}</p>
              <div className="flex items-center justify-between text-[11px] text-muted">
                <span>{p.rules} rules</span>
                <span>updated {utcStamp(p.updatedAt).slice(0, 10)}</span>
              </div>
              <Accordion type="single" collapsible>
                <AccordionItem value="rules" className="border-0">
                  <AccordionTrigger className="text-[11.5px]">Rule summary</AccordionTrigger>
                  <AccordionContent>
                    <ul className="list-inside list-disc space-y-0.5">
                      {Array.from({ length: p.rules }, (_, i) => (
                        <li key={i}>
                          rule_{p.id}_r{i + 1} · {p.scope} · {p.status === "enforced" ? "deny" : "warn"} on match
                        </li>
                      ))}
                    </ul>
                  </AccordionContent>
                </AccordionItem>
              </Accordion>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
