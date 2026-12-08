import Link from "next/link";
import {
  ArrowRight,
  BadgeCheck,
  FlaskConical,
  GitBranch,
  Radar,
  Scale,
  ShieldCheck,
} from "lucide-react";
import { TracewardenLockup, TracewardenMark } from "@/components/brand/tracewarden-mark";
import { BrandSignal } from "@/components/brand/brand-signal";
import { Button } from "@/components/ui/button";

/**
 * Landing page. Root `/` previously redirected straight into the workspace;
 * this page gives the product an entry point and routes into the workspace,
 * the signature demo and the auth pages.
 *
 * Honest-mode note: this build runs the workspace against local fixtures and
 * clearly-labeled local adapters (no live chain, no production services).
 */

const PILLARS = [
  {
    icon: BadgeCheck,
    title: "Evidence-verified findings",
    body: "A plausible narrative earns nothing. Every finding must cite real trace events; the evidence verification engine rejects unsupported claims, broken references and contradictory classifications.",
  },
  {
    icon: Scale,
    title: "Independent validator evaluation",
    body: "Validators score miners against hidden benchmark scenarios with controlled ground truth - threat localization, evidence grounding, remediation replay and confidence calibration - then prepare normalized weights for the chain.",
  },
  {
    icon: FlaskConical,
    title: "Remediation replay, not vibes",
    body: "Proposed containment is replayed in an isolated sandbox against the original trace. A remediation ships only when it blocks the unsafe behavior without breaking legitimate function.",
  },
] as const;

const FLOW = [
  { step: "01", title: "Trace ingested", body: "Agent execution events are validated and normalized into a common forensic model." },
  { step: "02", title: "Miners analyze independently", body: "Competing miner implementations return structured assessments with cited evidence." },
  { step: "03", title: "Validators verify", body: "Evidence references are checked, findings are scored against hidden ground truth." },
  { step: "04", title: "Weights on chain", body: "Performance becomes normalized Bittensor weights - traceable to evaluation records." },
  { step: "05", title: "Remediation replayed", body: "Recommended containment is proven in the sandbox before anyone acts on it." },
] as const;

export default function LandingPage() {
  return (
    <div className="relative z-10 flex min-h-screen flex-col">
      <header className="flex h-16 items-center justify-between border-b border-hairline px-6 backdrop-blur">
        <TracewardenLockup size={22} />
        <nav aria-label="Landing" className="flex items-center gap-2">
          <Button asChild variant="ghost">
            <Link href="/login">Sign in</Link>
          </Button>
          <Button asChild variant="secondary">
            <Link href="/signup">Create account</Link>
          </Button>
          <Button asChild variant="primary" className="hidden sm:inline-flex">
            <Link href="/overview/command-center">
              Open workspace
              <ArrowRight className="ml-1.5 h-3.5 w-3.5" aria-hidden />
            </Link>
          </Button>
        </nav>
      </header>

      <main className="flex-1">
        {/* Hero */}
        <section className="mx-auto grid w-full max-w-7xl items-center gap-10 px-6 py-16 lg:grid-cols-[1.1fr_0.9fr] lg:py-24">
          <div>
            <p className="mb-4 inline-flex items-center gap-2 rounded-sm border border-hairline bg-obsidian-900/70 px-2.5 py-1 font-mono text-[11px] uppercase tracking-[0.16em] text-secondary">
              <Radar className="h-3.5 w-3.5 text-signal" aria-hidden />
              Bittensor subnet · agent security intelligence
            </p>
            <h1 className="max-w-xl font-display text-4xl font-semibold leading-[1.08] tracking-tight sm:text-5xl">
              Independent verification for{" "}
              <span className="text-signal">autonomous AI agents</span>.
            </h1>
            <p className="mt-5 max-w-xl text-[15px] leading-relaxed text-secondary">
              TRACEWARDEN is a decentralized security intelligence network. Independent miners
              analyze agent execution traces; independent validators verify the evidence, replay the
              remediation and score the work on chain. The commodity is not another alert feed -
              it is <span className="text-[color:var(--wc-text-primary)]">evidence-grounded agent execution risk intelligence</span>.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Button asChild variant="primary" size="lg">
                <Link href="/overview/command-center">
                  Open the workspace
                  <ArrowRight className="ml-2 h-4 w-4" aria-hidden />
                </Link>
              </Button>
              <Button asChild variant="secondary" size="lg">
                <Link href="/research/signature-demo">Watch the signature demo</Link>
              </Button>
            </div>
            <p className="mt-4 font-mono text-[11px] text-muted">
              No account needed to explore - the workspace opens in local demonstration mode.
            </p>
          </div>
          <div className="relative aspect-square w-full max-w-[520px] justify-self-center">
            <BrandSignal className="absolute inset-0" />
          </div>
        </section>

        {/* Pillars */}
        <section aria-labelledby="pillars-heading" className="border-y border-hairline bg-obsidian-900/40">
          <div className="mx-auto w-full max-w-7xl px-6 py-16">
            <h2 id="pillars-heading" className="font-display text-2xl font-semibold tracking-tight">
              Verification is the product
            </h2>
            <p className="mt-2 max-w-2xl text-sm text-secondary">
              Three mechanisms separate TRACEWARDEN from a prompt-injection wrapper with a dashboard.
            </p>
            <div className="mt-10 grid gap-5 md:grid-cols-3">
              {PILLARS.map((p) => (
                <article key={p.title} className="panel rounded-lg p-5">
                  <p.icon className="h-5 w-5 text-signal" aria-hidden />
                  <h3 className="mt-3 font-display text-[15px] font-semibold">{p.title}</h3>
                  <p className="mt-2 text-[13px] leading-relaxed text-secondary">{p.body}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* Network flow */}
        <section aria-labelledby="flow-heading" className="mx-auto w-full max-w-7xl px-6 py-16">
          <h2 id="flow-heading" className="font-display text-2xl font-semibold tracking-tight">
            How a trace becomes verified intelligence
          </h2>
          <ol className="mt-10 grid gap-4 lg:grid-cols-5">
            {FLOW.map((f) => (
              <li
                key={f.step}
                className="rounded-lg border border-hairline bg-obsidian-900/50 p-4 transition-colors hover:border-signal/30 hover:bg-obsidian-900/80"
              >
                <span className="font-mono text-[11px] text-signal">{f.step}</span>
                <h3 className="mt-1.5 font-display text-[14px] font-semibold">{f.title}</h3>
                <p className="mt-1.5 text-[12.5px] leading-relaxed text-secondary">{f.body}</p>
              </li>
            ))}
          </ol>
          <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-2 text-[12px] text-muted">
            <span className="inline-flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4 text-signal" aria-hidden /> Sybil, collusion and evidence-fabrication countermeasures
            </span>
            <span className="inline-flex items-center gap-1.5">
              <GitBranch className="h-4 w-4 text-intelligence" aria-hidden /> Versioned benchmarks, scoring and challenge rotation
            </span>
          </div>
        </section>

        {/* CTA */}
        <section className="border-t border-hairline bg-obsidian-900/40">
          <div className="mx-auto flex w-full max-w-7xl flex-col items-start gap-5 px-6 py-14 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="font-display text-xl font-semibold tracking-tight">See a real investigation</h2>
              <p className="mt-1.5 max-w-xl text-[13px] text-secondary">
                The signature demo submits a contaminated agent trace to five independent miner
                implementations and shows the validator separate accurate analysis from incomplete
                evidence, false positives, caching and fabrication.
              </p>
            </div>
            <Button asChild variant="primary" size="lg" className="shrink-0">
              <Link href="/research/signature-demo">
                Open the demo
                <ArrowRight className="ml-2 h-4 w-4" aria-hidden />
              </Link>
            </Button>
          </div>
        </section>
      </main>

      <footer className="border-t border-hairline px-6 py-6">
        <div className="mx-auto flex w-full max-w-7xl flex-col gap-3 text-[11.5px] text-muted sm:flex-row sm:items-center sm:justify-between">
          <span className="inline-flex items-center gap-2">
            <TracewardenMark size={14} />
            TRACEWARDEN · 2026 Bittensor Global Hackathon, Track 1
          </span>
          <span className="max-w-xl">
            This build runs in local demonstration mode: analysis, benchmarks and economics are real
            implementations with clearly-labeled local adapters; no live Bittensor chain or
            production services are connected from this page.
          </span>
        </div>
      </footer>
    </div>
  );
}
