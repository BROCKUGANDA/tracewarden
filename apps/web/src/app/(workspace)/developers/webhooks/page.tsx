import { PageHeader } from "@/components/data/page-header";
import { WebhooksView } from "./webhooks-view";

export const metadata = { title: "Webhooks" };

export default function WebhooksPage() {
  return (
    <div>
      <PageHeader eyebrow="Developers" title="Webhooks" description="HTTPS endpoints that receive signed event deliveries. Verify the signature header before trusting a payload." />
      <WebhooksView />
    </div>
  );
}
