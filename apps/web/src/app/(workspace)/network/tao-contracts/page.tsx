"use client";

import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { TaoContractsView } from "@/components/tao/tao-contracts-view";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";

export default function TaoContractsPage() {
  const apiStatus = useApiStatus();
  return (
    <div>
      <PageHeader
        eyebrow="Network"
        title="TAO Contracts"
        description="Every Tracewarden TAO contract and precompile surface on Bittensor EVM: deployed addresses with bytecode-verification status, live balances and stake, and wallet-signed actions (wrap, stake, bridge, subscribe). The API builds unsigned transactions; your wallet signs."
      />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/tao/contracts")} />
      </div>
      <TaoContractsView />
    </div>
  );
}
