import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Terms of service",
  description:
    "Terms governing use of the TRACEWARDEN site, workspace, demonstration environment and participation in the SAMURAI Bittensor subnet.",
  alternates: { canonical: "/legal/terms" },
};

const UPDATED = "2026-01-01";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-10">
      <h2 className="font-display text-xl font-semibold tracking-tight">{title}</h2>
      <div className="mt-3 space-y-3 text-[13.5px] leading-relaxed text-secondary">{children}</div>
    </section>
  );
}

export default function TermsPage() {
  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-14 sm:px-6">
      <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">Legal · updated {UPDATED}</p>
      <h1 className="mt-2 font-display text-3xl font-semibold tracking-tight sm:text-4xl">Terms of service</h1>
      <p className="mt-5 text-[14px] leading-relaxed text-secondary">
        These terms govern your use of the TRACEWARDEN website, workspace and demonstration environment
        (together, the &ldquo;Service&rdquo;). By using the Service you agree to them.
      </p>

      <Section title="1. The Service is a demonstration">
        <p>
          TRACEWARDEN is provided for evaluation and research, in connection with the 2026 Bittensor Global
          Hackathon. The workspace runs in local demonstration mode with clearly-labeled local adapters;
          features, data and network views may be simulated, incomplete or change without notice. We make
          no commitment to availability, uptime or continued operation.
        </p>
      </Section>

      <Section title="2. No financial advice; testnet tokens">
        <p>
          Nothing in the Service is financial, investment or legal advice. The SAMURAI subnet
          is being proven on the Bittensor <span className="text-[color:var(--wc-text-primary)]">devnet</span> (netuid 3, neuron UID 276; testnet NetUID registration pending verification);
          testnet TAO and testnet alpha are faucet tokens with no monetary value. Any decision to stake,
          run miners or validators, or deploy capital in connection with Bittensor is solely your own, at
          your own risk.
        </p>
      </Section>

      <Section title="3. Acceptable use">
        <p>You agree not to:</p>
        <ul className="list-disc space-y-1.5 pl-5">
          <li>attack, overload, scan or probe the deployed infrastructure, or bypass its rate limits and authentication;</li>
          <li>submit malicious payloads, stolen data, or other people&rsquo;s traces you have no right to use;</li>
          <li>misrepresent the Service as your own product, or present simulated data as live results;</li>
          <li>use the Service to violate applicable law, including sanctions and export controls.</li>
        </ul>
      </Section>

      <Section title="4. Subnet participation">
        <p>
          If you register on the SAMURAI subnet as a miner or validator, you are responsible for your own
          keys, wallets and operational security. Never share hotkeys or private keys with any service,
          including this one. The incentive mechanism, scoring and hyperparameters may be modified or
          paused at any time during the testnet phase.
        </p>
      </Section>

      <Section title="5. Intellectual property">
        <p>
          The TRACEWARDEN source is published under its repository license. Brand assets (the TRACEWARDEN name and
          mark) may not be used to imply endorsement, or to promote tokens, forks or services not operated
          by the project.
        </p>
      </Section>

      <Section title="6. Disclaimer and limitation of liability">
        <p>
          The Service is provided &ldquo;as is&rdquo; without warranties of any kind. To the maximum extent
          permitted by law, the TRACEWARDEN contributors are not liable for any indirect, incidental or
          consequential damages, or for any loss of data, profits or staked tokens arising from use of the
          Service or the subnet.
        </p>
      </Section>

      <Section title="7. Changes">
        <p>
          We may update these terms as the platform evolves; the date above reflects the current version.
          Continued use after changes constitutes acceptance.
        </p>
      </Section>
    </div>
  );
}
