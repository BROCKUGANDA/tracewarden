import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, ShieldAlert, Wallet } from "lucide-react";
import { Button } from "@/components/ui/button";

export const metadata: Metadata = {
  title: "Stake in SAMURAI",
  description:
    "How to register as a miner or validator, and how subnet staking works (devnet proof: netuid 3; testnet NetUID pending verification).",
  alternates: { canonical: "/invest" },
};

/**
 * Public "invest" page. Honest-mode: the SAMURAI subnet pipeline is proven on
 * Bittensor **devnet** (netuid 3). Testnet TAO and testnet alpha carry no
 * monetary value; this page explains the mechanics without presenting them as
 * a financial opportunity. A testnet NetUID is pending verification - do not
 * stake against an unverified NetUID.
 *
 * Chain-verified facts (devnet, bittensor SDK v11):
 * - hotkey 5GuRswcC...HHHH registered on devnet netuid 3 as UID 276
 *   (registration tx 2045821-0007); weights submitted and revealed on chain
 *   (tx 2045927-0006, SubtensorModule.Weights[3][276] read back).
 */

const STEPS = [
  {
    step: "01",
    title: "Get testnet TAO",
    body: "Create a Bittensor wallet and top it up from the testnet faucet. Every btcli command below targets the test network explicitly.",
    code: `btcli wallet create --wallet samurai
# Fund the coldkey from the testnet faucet, then check:
btcli wallet balance --wallet samurai -n test`,
  },
  {
    step: "02",
    title: "Inspect the SAMURAI subnet",
    body: "SAMURAI's validator/miner neuron is proven on devnet netuid 3, UID 276. Check subnet state before committing stake; replace <NETUID> below with the verified NetUID for your target network.",
    code: `# Devnet proof (netuid 3, UID 276); substitute your verified <NETUID>/<NETWORK>:
btcli subnets show <NETUID> -n <NETWORK>
btcli subnets burn-cost <NETUID> -n <NETWORK>`,
  },
  {
    step: "03",
    title: "Stake TAO into the subnet",
    body: "Staking swaps your TAO into the subnet's alpha token at the pool price (fees and slippage apply). Quoting first shows what you get before you commit.",
    code: `# Preview the swap (recommended):
btcli stake quote-add --netuid <NETUID> --amount-tao 0.1 --wallet tracewarden -n <NETWORK>

# Commit:
btcli stake add --netuid <NETUID> --amount-tao 0.1 --wallet tracewarden -n <NETWORK> --yes`,
  },
  {
    step: "04",
    title: "Track your position",
    body: "Your alpha earns a share of subnet emissions distributed by the SAMURAI incentive mechanism. Unstaking swaps alpha back to TAO through the same pool.",
    code: `btcli wallet overview --wallet tracewarden -n <NETWORK> --netuid <NETUID>
btcli stake remove --netuid <NETUID> --amount-alpha 0.05 --wallet tracewarden -n <NETWORK> --yes`,
  },
] as const;

export default function InvestPage() {
  return (
    <div className="mx-auto w-full max-w-5xl px-4 py-14 sm:px-6">
      <p className="mb-4 inline-flex items-center gap-2 rounded-sm border border-hairline bg-obsidian-900/70 px-2.5 py-1 font-mono text-[11px] uppercase tracking-[0.16em] text-secondary">
        <Wallet className="h-3.5 w-3.5 text-signal" aria-hidden />
        Bittensor devnet proof · netuid 3
      </p>
      <h1 className="max-w-2xl font-display text-3xl font-semibold leading-tight tracking-tight sm:text-4xl">
        Stake in SAMURAI
      </h1>
      <p className="mt-5 max-w-2xl text-[15px] leading-relaxed text-secondary">
        The SAMURAI subnet pipeline is proven on Bittensor <span className="text-[color:var(--wc-text-primary)]">devnet</span> as
        subnet <span className="font-mono text-signal">3</span> (testnet NetUID registration pending verification),
        where its neuron is registered as <span className="font-mono text-signal">UID 276</span>. Participants stake
        TAO into the subnet&rsquo;s alpha pool; emissions are distributed to registered neurons by the SAMURAI incentive
        mechanism - evidence-grounded threat analysis, scored by independent validators.
      </p>

      <div
        className="mt-8 rounded-lg border border-[color:var(--semantic-warning)]/30 bg-[color:var(--semantic-warning)]/5 p-4"
        role="note"
        aria-label="Risk notice"
      >
        <h2 className="flex items-center gap-2 font-display text-[14px] font-semibold text-[color:var(--semantic-warning)]">
          <ShieldAlert className="h-4 w-4" aria-hidden />
          Read this first
        </h2>
        <ul className="mt-2 list-disc space-y-1.5 pl-5 text-[12.5px] leading-relaxed text-secondary">
          <li>
            This subnet runs on <span className="text-[color:var(--wc-text-primary)]">testnet</span>. Testnet TAO and
            testnet alpha are faucet tokens with <span className="text-[color:var(--wc-text-primary)]">no monetary value</span>.
          </li>
          <li>
            Nothing here is financial advice or an offer to sell securities. Staking into any subnet carries risk,
            including loss of stake through mechanism changes, slippage and pool dynamics.
          </li>
          <li>
            The SAMURAI incentive mechanism is under active evaluation on testnet. Emission behavior may change without
            notice as the mechanism is tuned.
          </li>
        </ul>
      </div>

      <section aria-labelledby="how-heading" className="mt-12">
        <h2 id="how-heading" className="font-display text-2xl font-semibold tracking-tight">
          How to participate
        </h2>
        <ol className="mt-8 space-y-6">
          {STEPS.map((s) => (
            <li
              key={s.step}
              className="rounded-lg border border-hairline bg-obsidian-900/50 p-5 transition-colors hover:border-signal/30"
            >
              <div className="flex flex-col gap-3 sm:flex-row sm:items-baseline sm:gap-4">
                <span className="shrink-0 font-mono text-[12px] text-signal">{s.step}</span>
                <div className="min-w-0 flex-1">
                  <h3 className="font-display text-[15px] font-semibold">{s.title}</h3>
                  <p className="mt-1.5 text-[13px] leading-relaxed text-secondary">{s.body}</p>
                  <pre className="mt-3 overflow-x-auto rounded-md border border-hairline bg-obsidian-950 p-3 font-mono text-[11.5px] leading-relaxed text-[color:var(--wc-text-primary)]">
                    <code>{s.code}</code>
                  </pre>
                </div>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="id-heading" className="mt-12">
        <h2 id="id-heading" className="font-display text-xl font-semibold tracking-tight">
          On-chain identity
        </h2>
        <dl className="mt-5 grid gap-4 rounded-lg border border-hairline bg-obsidian-900/50 p-5 sm:grid-cols-2">
          <div>
            <dt className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted">Network</dt>
            <dd className="mt-1 font-mono text-[13px] text-[color:var(--wc-text-primary)]">devnet (dev.chain.opentensor.ai:443); testnet NetUID pending</dd>
          </div>
          <div>
            <dt className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted">Netuid</dt>
            <dd className="mt-1 font-mono text-[13px] text-signal">3 (devnet)</dd>
          </div>
          <div>
            <dt className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted">SAMURAI UID</dt>
            <dd className="mt-1 font-mono text-[13px] text-signal">276</dd>
          </div>
          <div>
            <dt className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted">Hotkey</dt>
            <dd className="mt-1 break-all font-mono text-[12px] text-[color:var(--wc-text-primary)]">
              5GuRswcCUpJGSvaGQu9hhpBm9HEcJDHzXKJY5Xv4ehQhHKHH
            </dd>
          </div>
          <div>
            <dt className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted">SAMU ERC-20 (EVM, chain 945)</dt>
            <dd className="mt-1 break-all font-mono text-[12px] text-signal">
              0x4a9b3ac30ce2d7da963010cdb6a2d55e58d14bf7
            </dd>
          </div>
          <div>
            <dt className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted">EVM deployer</dt>
            <dd className="mt-1 break-all font-mono text-[12px] text-[color:var(--wc-text-primary)]">
              0x4f478d0c02d1d93a49c6d1dd4bf3f8b612a41065
            </dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted">Registration evidence</dt>
            <dd className="mt-1 font-mono text-[12px] text-[color:var(--wc-text-primary)]">
              devnet registration tx 2045821-0007 (UID 276) · weights tx 2045927-0006 · ERC-20 deploy tx 0xb019e35b7baa5efeedad51ccd71aeb697901a88094f56628aaf89409a55fdd71
            </dd>
          </div>
        </dl>
        <p className="mt-3 text-[11.5px] leading-relaxed text-muted">
          Verify independently on devnet (netuid 3, UID 276) or query the endpoint directly. Bittensor is a Substrate chain whose subnet identity is the netuid and
          hotkey above; SAMURAI also publishes a standard ERC-20 (SAMU, fixed 1B supply) on the Subtensor
          EVM - testnet chain ID 945, RPC <span className="font-mono">https://test.chain.opentensor.ai</span> -
          as an interoperability representation. It is not subnet alpha and confers no claim on emissions;
          testnet tokens carry no monetary value.
        </p>
      </section>

      <section aria-labelledby="supply-heading" className="mt-12">
        <h2 id="supply-heading" className="font-display text-xl font-semibold tracking-tight">
          How SAMU demand is created
        </h2>
        <ul className="mt-4 list-disc space-y-2 pl-5 text-[13.5px] leading-relaxed text-secondary">
          <li>
            <span className="text-[color:var(--wc-text-primary)]">Staking is the primary buy engine.</span>{" "}
            Staking TAO into a subnet buys alpha from the subnet pool - that is the mechanism Bittensor
            gives every subnet, and the more analysis value the subnet proves, the more stake it attracts.
          </li>
          <li>
            <span className="text-[color:var(--wc-text-primary)]">Gamma burning removes supply.</span> Once
            gamma is enabled, every dollar of analysis purchased burns SAMURAI alpha, shrinking circulating
            supply as the commercial product grows.
          </li>
          <li>
            <span className="text-[color:var(--wc-text-primary)]">SAMU (EVM) is distributed from treasury</span>{" "}
            to customers who pay by card or gamma - never pre-sold, never airdropped to insiders. The 1B
            supply is fixed; there is no mint function.
          </li>
        </ul>
      </section>

      <section aria-labelledby="gamma-heading" className="mt-12">
        <h2 id="gamma-heading" className="font-display text-xl font-semibold tracking-tight">
          Gamma: the planned USD metering layer
        </h2>
        <p className="mt-3 text-[13.5px] leading-relaxed text-secondary">
          Bittensor&rsquo;s <span className="text-[color:var(--wc-text-primary)]">Gamma</span> credits are the
          commercial path for SAMURAI analysis: a customer burns subnet alpha to mint dollar-valued gamma
          (1&nbsp;γ per US$1 of burned alpha), holds it in a per-hotkey deposit, and spends it at services
          published on chain. The GammaPrecompile (<span className="font-mono">0x…0814</span>) exposes the full
          mint/move/spend surface. Current status, verified live on the test chain: minting
          returns <span className="font-mono text-[color:var(--semantic-warning)]">GammaDisabled</span> - gamma is
          switched off network-wide and per-subnet. It unlocks when root enables gamma network-wide and the
          subnet owner (or root) enables it on the subnet; TRACEWARDEN will enable it on its own mainnet
          subnet at launch and price analysis in gamma.
        </p>
      </section>

      <section className="mt-12 flex flex-col items-start gap-4 rounded-lg border border-hairline bg-obsidian-900/40 p-6 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="font-display text-lg font-semibold tracking-tight">Want to run the mechanism yourself?</h2>
          <p className="mt-1 max-w-xl text-[13px] leading-relaxed text-secondary">
            The workspace opens in local demonstration mode - no account, no stake, full trace-to-verification
            lifecycle on clearly-labeled local adapters.
          </p>
        </div>
        <Button asChild variant="primary" size="lg" className="shrink-0">
          <Link href="/overview/command-center">
            Open the workspace
            <ArrowRight className="ml-2 h-4 w-4" aria-hidden />
          </Link>
        </Button>
      </section>
    </div>
  );
}
