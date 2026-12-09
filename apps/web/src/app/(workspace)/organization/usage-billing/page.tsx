import { PageHeader } from "@/components/data/page-header";
import { UsageBillingView } from "./usage-billing-view";

export const metadata = { title: "Usage & Billing" };

export default function UsageBillingPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Organization"
        title="Usage & Billing"
        description="Metered usage from the TRACEWARDEN API, plus plan, seats and the next invoice. Plan and seat fields are demo values for this workspace."
      />
      <UsageBillingView />
    </div>
  );
}
