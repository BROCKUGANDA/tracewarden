import { PageHeader } from "@/components/data/page-header";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { DOC_SECTIONS } from "@/lib/api";

export const metadata = { title: "Documentation" };

export default function DocumentationPage() {
  return (
    <div>
      <PageHeader eyebrow="Developers" title="Documentation" description="Concepts and guides for the TRACEWARDEN trace model, challenges, verification and webhooks." />
      <div className="grid gap-3 lg:grid-cols-[200px_minmax(0,1fr)]">
        <nav aria-label="Documentation contents" className="panel h-max rounded-lg p-2">
          <ul className="space-y-0.5">
            {DOC_SECTIONS.map((d) => (
              <li key={d.slug}>
                <a href={`#${d.slug}`} className="block rounded px-2 py-1.5 text-[12px] text-secondary hover:bg-obsidian-800/60 hover:text-[color:var(--wc-text-primary)]">
                  {d.title}
                </a>
              </li>
            ))}
          </ul>
        </nav>
        <div className="space-y-3">
          {DOC_SECTIONS.map((d) => (
            <Card key={d.slug} id={d.slug} className="scroll-mt-20">
              <CardHeader>
                <div>
                  <CardTitle>{d.title}</CardTitle>
                  <CardDescription>{d.summary}</CardDescription>
                </div>
              </CardHeader>
              <CardContent>
                <p className="text-[12.5px] leading-relaxed text-secondary">{d.body}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
}
