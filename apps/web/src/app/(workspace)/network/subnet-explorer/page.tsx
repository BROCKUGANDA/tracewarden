import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { SubnetExplorerView } from "@/components/subnet/subnet-explorer-view";
import { NETWORK_OVERVIEW, OBSERVATION_WINDOW } from "@/lib/api";

export const metadata = { title: "Subnet Explorer" };

export default function SubnetExplorerPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Network"
        title="Subnet Explorer"
        description="Interactive 3D map of validators and miners. Node size encodes role; distance from the core encodes benchmark score. Falls back to a static, keyboard-navigable view for reduced motion or when WebGL is unavailable."
      />
      <div className="mb-3">
        <SourceLabel source={{ label: "subnet/nodes (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: NETWORK_OVERVIEW.updatedAt }} />
      </div>
      <SubnetExplorerView />
    </div>
  );
}
