import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { TaoContractsView } from "@/components/tao/tao-contracts-view";

export const metadata = { title: "TAO Contracts" };

export default function TaoContractsPage() {
  const now = new Date().toISOString();
  return (
    <div>
      <PageHeader
        eyebrow="Network"
        title="TAO Contracts"
        description="Every Tracewarden TAO contract and precompile surface on Bittensor EVM: deployed addresses with bytecode-verification status, live balances and stake, and wallet-signed actions (wrap, stake, bridge, subscribe). The API builds unsigned transactions; your wallet signs."
      />
      <div className="mb-3">
        <SourceLabel source={{ label: "tao/contracts + tao/balances", mode: "live", observedFrom: now, observedTo: now }} />
      </div>
      <TaoContractsView />
    </div>
  );
}
