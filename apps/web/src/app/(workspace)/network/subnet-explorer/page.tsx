import { PageHeader } from "@/components/data/page-header";
import { SubnetExplorerView } from "@/components/subnet/subnet-explorer-view";

export const metadata = { title: "Subnet Explorer" };

export default function SubnetExplorerPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Network"
        title="Subnet Explorer"
        description="The live metagraph read from chain: every validator and miner with its stake, rank, trust and emission. Node size encodes role; the graph links validators to the neurons they set weights on. Falls back to a static, keyboard-navigable view for reduced motion or when WebGL is unavailable."
      />
      <SubnetExplorerView />
    </div>
  );
}
