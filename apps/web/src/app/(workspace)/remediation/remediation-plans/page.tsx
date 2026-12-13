import { PageHeader } from "@/components/data/page-header";
import { RemediationPlansView } from "./remediation-plans-view";

export const metadata = { title: "Remediation Plans" };

export default function RemediationPlansPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Remediation"
        title="Remediation Plans"
        description="Fixes for incidents, tracked from proposal through approval and execution. Destructive steps require human approval (see Policy Library)."
      />
      <RemediationPlansView />
    </div>
  );
}
