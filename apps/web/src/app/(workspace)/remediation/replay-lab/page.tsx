import { PageHeader } from "@/components/data/page-header";
import { ReplayLabView } from "./replay-lab-view";

export const metadata = { title: "Replay Lab" };

export default function ReplayLabPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Remediation"
        title="Replay Lab"
        description="Re-run a trace against a baseline to see what a policy change would do. Each replay record captures the run status and its detail payload."
      />
      <ReplayLabView />
    </div>
  );
}
