import { PageHeader } from "@/components/data/page-header";
import { DataPrivacyView } from "./data-privacy-view";

export const metadata = { title: "Data Privacy" };

export default function DataPrivacyPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Settings"
        title="Data Privacy"
        description="Retention, telemetry, redaction and data residency for this organization."
      />
      <DataPrivacyView />
    </div>
  );
}
