import { PageHeader } from "@/components/data/page-header";
import { VerificationHistoryView } from "./verification-history-view";

export const metadata = { title: "Verification History" };

export default function VerificationHistoryPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Remediation"
        title="Verification History"
        description="How validator verification judged each miner finding. A finding only counts toward precision once it is verified."
      />
      <VerificationHistoryView />
    </div>
  );
}
