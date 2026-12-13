import Link from "next/link";
import { PageHeader } from "@/components/data/page-header";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";

export const metadata = { title: "Integrations" };

/**
 * Only integration surfaces that exist in this repository. There are no
 * SIEM / ticketing / messaging connectors, so none are listed with an
 * invented "connected" status.
 */
const SURFACES = [
  {
    id: "webhooks",
    name: "Webhooks",
    description:
      "Signed HTTPS deliveries of billing and platform events, with per-endpoint secrets, delivery history and replay.",
    href: "/developers/webhooks",
    action: "Manage webhooks",
  },
  {
    id: "sdks",
    name: "SDKs",
    description: "Official TypeScript and Python clients for submitting traces and reading findings.",
    href: "/developers/sdks",
    action: "See the SDKs",
  },
  {
    id: "trace-adapters",
    name: "Trace adapters",
    description:
      "Normalize an external agent framework's payload into a TRACEWARDEN trace with POST /api/v1/traces/adapters (requires the ingestion gateway deployment).",
    href: "/developers/documentation",
    action: "Read the API docs",
  },
  {
    id: "rest-api",
    name: "REST API",
    description:
      "Every capability is available as HTTP/JSON with least-privilege API keys, so any stack can integrate without a connector.",
    href: "/developers/api-explorer",
    action: "Try the API",
  },
] as const;

export default function IntegrationsPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Developers"
        title="Integrations"
        description="The integration surfaces TRACEWARDEN actually ships. There are no third-party connectors in this repository."
      />
      <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
        {SURFACES.map((surface) => (
          <Card key={surface.id}>
            <CardHeader>
              <div>
                <CardTitle className="text-[13px]">{surface.name}</CardTitle>
                <CardDescription>{surface.description}</CardDescription>
              </div>
            </CardHeader>
            <CardContent className="pt-0">
              <Link className="text-[11.5px] text-signal hover:underline" href={surface.href}>
                {surface.action}
              </Link>
            </CardContent>
          </Card>
        ))}
      </div>
      <p className="mt-3 text-[11px] text-muted">
        Need a connector? Consume the webhooks or the REST API from your own service; no
        Splunk/Jira/Slack/PagerDuty integration is implemented here.
      </p>
    </div>
  );
}
