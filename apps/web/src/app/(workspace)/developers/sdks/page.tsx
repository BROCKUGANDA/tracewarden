import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { SDKS, OBSERVATION_WINDOW } from "@/lib/api";

export const metadata = { title: "SDKs" };

const SNIPPETS: Record<string, string> = {
  TypeScript: `import { Tracewarden } from "@tracewarden/sdk";

const tw = new Tracewarden({ apiKey: process.env.TRACEWARDEN_API_KEY! });
const trace = await tw.traces.submit(normalizedTrace);
const findings = await tw.traces.findings(trace.trace_id);`,
  Python: `from tracewarden import Tracewarden

tw = Tracewarden(api_key=os.environ["TRACEWARDEN_API_KEY"])
trace = tw.traces.submit(normalized_trace)
findings = tw.traces.findings(trace.trace_id)`,
  Rust: `use tracewarden_sdk::Client;

let tw = Client::new(std::env::var("TRACEWARDEN_API_KEY")?);
let trace = tw.traces().submit(&normalized_trace).await?;
let findings = tw.traces().findings(&trace.trace_id).await?;`,
};

export default function SdksPage() {
  return (
    <div>
      <PageHeader eyebrow="Developers" title="SDKs" description="Official client libraries for submitting traces and reading findings. Versions shown are the published package versions." />
      <div className="mb-3">
        <SourceLabel source={{ label: "sdk/registry (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        {SDKS.map((sdk) => (
          <Card key={sdk.language}>
            <CardHeader>
              <div>
                <CardTitle className="flex items-center gap-2">
                  {sdk.language}
                  <Badge variant={sdk.status === "stable" ? "signal" : "outline"}>{sdk.status}</Badge>
                </CardTitle>
                <CardDescription className="font-mono">
                  {sdk.package} · v{sdk.version}
                </CardDescription>
              </div>
            </CardHeader>
            <CardContent className="space-y-2">
              <pre className="overflow-auto rounded-md border border-hairline bg-obsidian-950 p-2.5 font-mono text-[10.5px] text-secondary">{sdk.install}</pre>
              <pre className="overflow-auto rounded-md border border-hairline bg-obsidian-950 p-2.5 font-mono text-[10.5px] leading-relaxed text-secondary">
                {SNIPPETS[sdk.language] ?? "// SDK not yet published for this language."}
              </pre>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
