import { PageHeader } from "@/components/data/page-header";
import { EnvironmentsView } from "./environments-view";

export const metadata = { title: "Environments" };

export default function EnvironmentsPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Organization"
        title="Environments"
        description="Where the workspace runs, grouped by project. Each environment is a deployment target with its own slug and kind."
      />
      <EnvironmentsView />
    </div>
  );
}
