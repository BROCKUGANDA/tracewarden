import { PageHeader } from "@/components/data/page-header";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

export const metadata = { title: "SDKs" };

/**
 * Only the two SDKs that exist in this repository are listed. Versions and
 * package names come from their manifests (packages/*-sdk), not from a
 * registry fixture.
 */
const SDKS = [
  {
    language: "TypeScript",
    package: "@tracewarden/sdk",
    version: "0.1.0",
    install: "bun add @tracewarden/sdk",
    snippet: `import { TracewardenClient } from "@tracewarden/sdk";

const client = new TracewardenClient({ baseUrl: "https://api.example" });
const findings = await client.allFindings();`,
  },
  {
    language: "Python",
    package: "tracewarden-sdk",
    version: "0.1.0",
    install: "uv add tracewarden-sdk",
    snippet: `from tracewarden_sdk import TracewardenClient

with TracewardenClient("https://api.example") as client:
    findings = client.all_findings()`,
  },
] as const;

export default function SdksPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Developers"
        title="SDKs"
        description="Official client libraries for submitting traces and reading findings."
      />
      <div className="grid gap-3 md:grid-cols-2">
        {SDKS.map((sdk) => (
          <Card key={sdk.language}>
            <CardHeader>
              <div>
                <CardTitle className="flex items-center gap-2">
                  {sdk.language}
                  <Badge variant="signal">in-repo</Badge>
                </CardTitle>
                <CardDescription className="font-mono">
                  {sdk.package} · v{sdk.version}
                </CardDescription>
              </div>
            </CardHeader>
            <CardContent className="space-y-2">
              <pre className="overflow-auto rounded-md border border-hairline bg-obsidian-950 p-2.5 font-mono text-[10.5px] text-secondary">{sdk.install}</pre>
              <pre className="overflow-auto rounded-md border border-hairline bg-obsidian-950 p-2.5 font-mono text-[10.5px] leading-relaxed text-secondary">
                {sdk.snippet}
              </pre>
            </CardContent>
          </Card>
        ))}
      </div>
      <p className="mt-3 text-[11px] text-muted">
        No Rust or Go SDK is published. The API speaks plain HTTP/JSON, so any language works
        without an official client.
      </p>
    </div>
  );
}
