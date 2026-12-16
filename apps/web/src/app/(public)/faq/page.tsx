import type { Metadata } from "next";
import Link from "next/link";
import { Button } from "@/components/ui/button";

export const metadata: Metadata = {
  title: "FAQ",
  description:
    "Frequently asked questions about TRACEWARDEN and the SAMURAI subnet: what it is, how the subnet works, how to stake testnet TAO, evidence verification, and how to participate as a miner or validator.",
  alternates: { canonical: "/faq" },
};

const FAQS = [
  {
    q: "What is TRACEWARDEN?",
    a: "TRACEWARDEN is the platform for the SAMURAI subnet - a decentralized security intelligence network on Bittensor. Independent miners analyze AI-agent execution traces and return structured threat findings with cited evidence; independent validators verify that the evidence actually exists, replay proposed remediations in an isolated sandbox, and score the work. Performance is published to the Bittensor chain as weights, which determine emissions.",
  },
  {
    q: "Which subnet and network is SAMURAI deployed on?",
    a: "The SAMURAI subnet pipeline is proven on Bittensor devnet as netuid 3 (TRACEWARDEN hotkey 5GuRswcCUpJGSvaGQu9hhpBm9HEcJDHzXKJY5Xv4ehQhHKHH registered as neuron UID 276, registration tx 2045821-0007; weights tx 2045927-0006). A testnet NetUID registration is pending verification - stake only against a NetUID you have verified on the target network.",
  },
  {
    q: "How do I stake in SAMURAI?",
    a: "Staking swaps your TAO into the subnet's alpha token at the pool price; your alpha then earns a share of emissions distributed by the incentive mechanism. Quote first with btcli stake quote-add, then btcli stake add --netuid <NETUID> --amount-tao 0.1 --wallet YOUR_WALLET -n <NETWORK> against a verified NetUID. Full step-by-step instructions are on the Stake in SAMURAI page.",
  },
  {
    q: "Is testnet stake worth anything?",
    a: "No. The SAMURAI subnet's testnet deployment uses faucet tokens: testnet TAO and testnet alpha have no monetary value. The testnet deployment exists to validate the mechanism - challenge distribution, evaluation, scoring and weight submission - before any mainnet deployment.",
  },
  {
    q: "What makes the SAMURAI subnet's commodity verifiable rather than just plausible text?",
    a: "Every miner finding must reference concrete trace events. The evidence verification engine checks that referenced events exist, are internally consistent, are temporally coherent and were produced by a recorded detection version. Findings that cannot cite real evidence are rejected regardless of how confident they sound. Findings are graded as observed, correlated, reproduced, verified or unresolved - never collapsed into a single green check.",
  },
  {
    q: "How are miners scored?",
    a: "Validators score miner responses against hidden benchmark scenarios with controlled ground truth. The score components include threat localization (did the miner point at the right events?), evidence grounding, severity and confidence calibration, false-positive control, remediation effectiveness, robustness on unseen scenarios, and latency. Component scores are published; no single opaque number decides everything.",
  },
  {
    q: "How does the SAMURAI subnet resist gaming, collusion and Sybil behavior?",
    a: "Hidden holdout scenarios rotate so memorization fails; miners cannot see evaluation ground truth; validator evaluation is independent of miner self-reporting; agreement is not treated as correctness; concentration and anomaly monitoring detect coordinated responses; and evidence references are checked mechanically, so fabricated citations fail validation.",
  },
  {
    q: "Can I run a SAMURAI subnet miner or validator?",
    a: "Yes - that is the point of a subnet. Miners implement the standard evaluation task interface (versioned, schema-validated responses with cited evidence) and compete on detection quality. Validators run the independent evaluation stack. The repository documents registration, configuration and the scoring contract.",
  },
  {
    q: "How is TRACEWARDEN monetized?",
    a: "Today: card billing through PayStack (with Dodo as an additional processor) for platform plans, metered by usage. Planned: Bittensor Gamma - the network's dollar-valued service credits - as the commercial metering layer. Customers would mint gamma by burning SAMURAI alpha (1 gamma per US$1 of burned alpha) and spend it at the subnet's published analysis services; the GammaPrecompile (0x…0814) exposes the full mint/move/spend surface. Gamma minting is currently disabled on testnet (the chain returns GammaDisabled); it unlocks when root enables gamma network-wide and the subnet owner enables it on the subnet - the plan for mainnet launch.",
  },
  {
    q: "Does TRACEWARDEN have a smart-contract address?",
    a: "Yes. TRACEWARDEN publishes a fixed-supply ERC-20 (SAMU, 1,000,000,000 units) on the Subtensor EVM at 0x4a9b3ac30ce2d7da963010cdb6a2d55e58d14bf7 (testnet chain ID 945, RPC https://test.chain.opentensor.ai, deployment tx 0xb019e35b7baa5efeedad51ccd71aeb697901a88094f56628aaf89409a55fdd71). The subnet's native identity on the Substrate layer remains the netuid and hotkey SS58 address (devnet proof: netuid 3, UID 276). SAMU is an interoperability representation - it is not subnet alpha and confers no claim on emissions. Only interact with this exact address; be wary of any other token or contract claiming to be SAMU or TRACEWARDEN.",
  },
  {
    q: "What data does the platform collect?",
    a: "The workspace demonstrates trace ingestion against local fixtures in this build. No sensitive payloads are stored by default; the design provides redaction, field-level filtering and retention controls. See the privacy policy for how the deployed site itself handles data.",
  },
] as const;

function JsonLd() {
  const data = {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    mainEntity: FAQS.map((f) => ({
      "@type": "Question",
      name: f.q,
      acceptedAnswer: { "@type": "Answer", text: f.a },
    })),
  };
  return (
    <script
      type="application/ld+json"
      dangerouslySetInnerHTML={{ __html: JSON.stringify(data) }}
    />
  );
}

export default function FaqPage() {
  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-14 sm:px-6">
      <JsonLd />
      <h1 className="font-display text-3xl font-semibold tracking-tight sm:text-4xl">
        Frequently asked questions
      </h1>
      <p className="mt-4 text-[15px] leading-relaxed text-secondary">
        Short answers about TRACEWARDEN and the SAMURAI subnet&rsquo;s mechanism, deployment and participation. For the full
        picture, open the <Link href="/overview/command-center" className="text-signal hover:underline">workspace</Link> or
        the <Link href="/invest" className="text-signal hover:underline">staking guide</Link>.
      </p>

      <div className="mt-10 space-y-3">
        {FAQS.map((f) => (
          <details
            key={f.q}
            className="group rounded-lg border border-hairline bg-obsidian-900/50 open:border-signal/30 open:bg-obsidian-900/80"
          >
            <summary className="cursor-pointer list-none px-5 py-4 font-display text-[14.5px] font-semibold marker:hidden focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-signal [&::-webkit-details-marker]:hidden">
              <span className="mr-2 font-mono text-[12px] text-signal group-open:rotate-90 inline-block transition-transform" aria-hidden>
                ▸
              </span>
              {f.q}
            </summary>
            <p className="px-5 pb-5 pl-11 text-[13.5px] leading-relaxed text-secondary">{f.a}</p>
          </details>
        ))}
      </div>

      <div className="mt-12 rounded-lg border border-hairline bg-obsidian-900/40 p-6">
        <h2 className="font-display text-lg font-semibold tracking-tight">Still have questions?</h2>
        <p className="mt-1.5 text-[13px] leading-relaxed text-secondary">
          Explore the live workspace - it opens without an account in local demonstration mode.
        </p>
        <Button asChild variant="primary" className="mt-4">
          <Link href="/overview/command-center">Open the workspace</Link>
        </Button>
      </div>
    </div>
  );
}
