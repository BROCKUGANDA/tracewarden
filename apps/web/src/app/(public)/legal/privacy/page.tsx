import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Privacy policy",
  description:
    "How TRACEWARDEN handles data across the public site, the workspace and the deployed demonstration environment.",
  alternates: { canonical: "/legal/privacy" },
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

export default function PrivacyPage() {
  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-14 sm:px-6">
      <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">Legal · updated {UPDATED}</p>
      <h1 className="mt-2 font-display text-3xl font-semibold tracking-tight sm:text-4xl">Privacy policy</h1>
      <p className="mt-5 text-[14px] leading-relaxed text-secondary">
        This policy describes how TRACEWARDEN (&ldquo;we&rdquo;) handles information on the public site at
        tracewarden.aiazimara.com and in its demonstration workspace. TRACEWARDEN is the platform for SAMURAI, a decentralized security
        intelligence platform built on the Bittensor network; the network itself (subtensor) is operated by
        third parties and governed by the Bittensor protocols, not by us.
      </p>

      <Section title="1. Information we do not collect">
        <p>
          The public site and the demonstration workspace run without accounts on this build. We do not run
          advertising trackers, sell data, or fingerprint visitors. No analytics that identify you across
          sites are present.
        </p>
      </Section>

      <Section title="2. Information the workspace processes locally">
        <p>
          The workspace opens in local demonstration mode: trace ingestion, threat analysis, benchmark
          evaluation and network views run against clearly-labeled local fixtures in your browser session.
          Traces you explore in this mode are generated or loaded client-side and are not transmitted to us.
        </p>
      </Section>

      <Section title="3. Information the deployed API processes">
        <p>
          The deployed API (tracewarden.aiazimara.com/api/v1) exists to serve the demonstration tenant.
          Requests authenticated with a tenant API key are processed to return traces, incidents and related
          records. We process:
        </p>
        <ul className="list-disc space-y-1.5 pl-5">
          <li>Request metadata (timestamps, status codes, request IDs) kept in server logs for security and reliability;</li>
          <li>Rate-limiting state (per-key request counters, short-lived);</li>
          <li>Tenant records you submit through the API, stored in the demonstration database.</li>
        </ul>
        <p>
          Demonstration data may be reset or deleted at any time without notice. Do not submit real secrets,
          personal data or production traces to the demonstration environment.
        </p>
      </Section>

      <Section title="4. Payments">
        <p>
          Commercial plans are billed through third-party payment processors (currently PayStack). Card
          details and payment credentials are handled entirely by the processor and its PCI-DSS controls;
          they never reach our servers. We receive and store only processor references needed to reconcile
          invoices (payment references, invoice identifiers, status events).
        </p>
      </Section>

      <Section title="5. Blockchain data">
        <p>
          Anything written to the Bittensor chain - registrations, commitments, weights - is public,
          permanent and outside our control. Wallet addresses associated with the SAMURAI subnet
          participation are public identifiers by design.
        </p>
      </Section>

      <Section title="6. Security">
        <p>
          The deployed site enforces HTTPS with HSTS, standard anti-clickjacking and content-type
          protections, and a strict content security posture. API keys are hashed at rest. If you believe
          you have found a security issue, please report it responsibly through the repository&rsquo;s
          security contact rather than public disclosure.
        </p>
      </Section>

      <Section title="7. Your choices">
        <p>
          Because the demonstration workspace stores no personal data server-side, there is generally
          nothing to export or delete. If you believe we hold personal data about you, contact us and we
          will respond as required by applicable law.
        </p>
      </Section>

      <Section title="8. Changes">
        <p>
          This policy may be updated as the platform evolves; the date above reflects the current version.
        </p>
      </Section>
    </div>
  );
}
