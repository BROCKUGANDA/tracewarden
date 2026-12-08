"use client";

/**
 * Signature Demo walkthrough (spec section 27).
 *
 * Renders a demo-run document produced by scripts/demo/orchestrate.py: the
 * controlled synthetic trace, five competing miner personas, the validator's
 * evidence verification and scoring, ranking, prepared weights, the simulated
 * chain submission and the remediation replay verdict. Every service's status
 * is printed exactly as recorded in the document.
 */
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, CircleSlash, FlaskConical, Info, Loader2 } from "lucide-react";
import { PageHeader } from "@/components/data/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { DEMO_RUN_URL, fetchDemoRun, type ComponentStatus, type DemoRun, type ServiceStatus } from "@/lib/demo-run";
import { shortKey, utcStamp } from "@/lib/utils";

const STATUS_STYLE: Record<ServiceStatus, string> = {
  available: "border-[color:var(--semantic-verified)]/40 text-[color:var(--semantic-verified)]",
  simulated: "border-[color:var(--semantic-medium)]/40 text-[color:var(--semantic-medium)]",
  unconfigured: "border-[color:var(--semantic-medium)]/40 text-[color:var(--semantic-medium)]",
  unavailable: "border-[color:var(--semantic-critical)]/40 text-[color:var(--semantic-critical)]",
  "not used": "border-hairline text-muted",
};

function ServiceStatusBadge({ status }: { status: ServiceStatus }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-sm border px-1.5 py-px text-[10px] font-medium uppercase tracking-wide ${STATUS_STYLE[status]}`}>
      {status === "available" ? <CheckCircle2 className="h-2.5 w-2.5" aria-hidden /> : status === "simulated" || status === "unconfigured" ? <Info className="h-2.5 w-2.5" aria-hidden /> : <CircleSlash className="h-2.5 w-2.5" aria-hidden />}
      {status}
    </span>
  );
}

function ComponentRow({ label, component }: { label: string; component: ComponentStatus }) {
  return (
    <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1 border-b border-hairline py-1.5 last:border-0">
      <span className="w-36 shrink-0 font-mono text-[11px] text-secondary">{label}</span>
      <ServiceStatusBadge status={component.status} />
      <span className="min-w-0 flex-1 text-[11px] text-muted">{component.detail}</span>
    </div>
  );
}

const pct = (v: number | null | undefined) => (v === null || v === undefined ? "—" : v.toFixed(3));

function Section({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <Card className="mb-4">
      <CardHeader>
        <CardTitle className="flex items-baseline gap-2">
          <span className="font-mono text-[11px] text-signal">{String(n).padStart(2, "0")}</span>
          <span>{title}</span>
        </CardTitle>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

function Run({ demo }: { demo: DemoRun }) {
  const best = demo.ranking[0];
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Badge variant="signal">recorded run</Badge>
        <span className="text-[11px] text-muted">
          generated {utcStamp(demo.meta.generated_at)} · scenario <span className="font-mono">{demo.meta.scenario.scenario}</span> · seed {demo.meta.scenario.seed ?? "—"} ·
          benchmark {demo.meta.benchmark_version} · scoring {demo.meta.scoring_version}
        </span>
      </div>

      <Card className="mb-4">
        <CardHeader>
          <CardTitle>Service status for this run</CardTitle>
          <CardDescription>Exactly as recorded by the orchestrator. Nothing here is upgraded to live.</CardDescription>
        </CardHeader>
        <CardContent>
          {Object.entries(demo.meta.components).map(([key, component]) => (
            <ComponentRow key={key} label={key} component={component} />
          ))}
        </CardContent>
      </Card>

      {demo.meta.warnings.length > 0 && (
        <div className="mb-4 rounded-sm border border-[color:var(--semantic-medium)]/40 px-3 py-2 text-[11.5px] text-[color:var(--semantic-medium)]">
          <p className="mb-1 flex items-center gap-1 font-medium uppercase tracking-wide">
            <AlertTriangle className="h-3 w-3" aria-hidden /> Honest limits
          </p>
          <ul className="list-disc pl-5">
            {demo.meta.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      <Section n={1} title="Original execution trace">
        <p className="mb-2 text-[11.5px] text-muted">
          <span className="font-mono">{demo.trace.trace_id}</span> · {demo.trace.events.length} events · source {demo.trace.source_system} · ground truth{" "}
          {demo.ground_truth.categories.length ? demo.ground_truth.categories.join(", ") : "benign"} (not sent to miners)
        </p>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Event</TableHead>
              <TableHead>Actor</TableHead>
              <TableHead>Action</TableHead>
              <TableHead>Tool</TableHead>
              <TableHead>Resource</TableHead>
              <TableHead>Result</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {demo.trace.events.map((e) => (
              <TableRow key={e.event_id}>
                <TableCell className="font-mono text-[11px]">{e.event_id}</TableCell>
                <TableCell className="text-[11.5px]">{e.actor}</TableCell>
                <TableCell className="text-[11.5px]">{e.action}</TableCell>
                <TableCell className="text-[11.5px]">{e.tool ?? "—"}</TableCell>
                <TableCell className="max-w-[260px] truncate font-mono text-[10.5px]" title={e.resource ?? undefined}>
                  {e.resource ?? "—"}
                </TableCell>
                <TableCell className="text-[11.5px]">{e.execution_result}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>

      <Section n={2} title="Suspicious activity">
        {demo.suspicious_activity.length === 0 ? (
          <p className="text-[12px] text-muted">No suspicious activity was identified.</p>
        ) : (
          <ul className="grid gap-2">
            {demo.suspicious_activity.map((s) => (
              <li key={`${s.event_id}-${s.category}`} className="rounded-sm border border-hairline px-2.5 py-1.5 text-[11.5px]">
                <span className="font-mono text-[10.5px] text-signal">{s.event_id}</span>{" "}
                <Badge className="ml-1">{s.category.replace(/_/g, " ")}</Badge>
                <p className="mt-1 text-muted">{s.reason}</p>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section n={3} title="Competing miner findings">
        <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
          {demo.personas.map((p) => (
            <div key={p.persona_id} className="rounded-sm border border-hairline px-2.5 py-2">
              <div className="flex items-center justify-between gap-2">
                <span className="font-display text-[12.5px] capitalize">{p.persona_id}</span>
                <span className="font-mono text-[11px] tabular">{pct(p.composite)}</span>
              </div>
              <p className="text-[10.5px] text-muted">{p.behavior}</p>
              <p className="mt-1 text-[11px]">
                verdict <span className="font-medium">{p.verdict}</span> · {p.findings} finding(s) · evidence {pct(p.evidence_score)}
              </p>
              {p.suspicion_flags.length > 0 && (
                <p className="mt-1 flex flex-wrap gap-1">
                  {p.suspicion_flags.map((f) => (
                    <Badge key={f} className="border-[color:var(--semantic-critical)]/40 text-[color:var(--semantic-critical)]">
                      {f}
                    </Badge>
                  ))}
                </p>
              )}
            </div>
          ))}
        </div>
      </Section>

      <Section n={4} title="Evidence verification results">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Persona</TableHead>
              <TableHead>Finding</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Valid refs</TableHead>
              <TableHead>Missing refs</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {demo.personas.flatMap((p) =>
              p.evidence_verification.map((v) => (
                <TableRow key={`${p.persona_id}-${v.finding_id}`}>
                  <TableCell className="text-[11.5px] capitalize">{p.persona_id}</TableCell>
                  <TableCell className="max-w-[280px] truncate font-mono text-[10.5px]" title={v.finding_id}>
                    {v.finding_id}
                  </TableCell>
                  <TableCell className="text-[11.5px]">{v.status.replace(/_/g, " ")}</TableCell>
                  <TableCell className="tabular">{v.valid_refs}</TableCell>
                  <TableCell className="max-w-[220px] truncate font-mono text-[10.5px]" title={v.missing_refs.join(", ")}>
                    {v.missing_refs.join(", ") || "—"}
                  </TableCell>
                </TableRow>
              )),
            )}
          </TableBody>
        </Table>
      </Section>

      <Section n={5} title="Scoring breakdown">
        <p className="mb-2 text-[11px] text-muted">
          weights:{" "}
          {Object.entries(demo.meta.scoring_weights)
            .map(([k, v]) => `${k} ${v.toFixed(2)}`)
            .join(" · ")}
        </p>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Persona</TableHead>
              <TableHead>Detection</TableHead>
              <TableHead>Evidence</TableHead>
              <TableHead>Remediation</TableHead>
              <TableHead>Calibration</TableHead>
              <TableHead>False positive</TableHead>
              <TableHead>Latency</TableHead>
              <TableHead>Composite</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {demo.personas.map((p) => (
              <TableRow key={p.persona_id}>
                <TableCell className="text-[11.5px] capitalize">{p.persona_id}</TableCell>
                <TableCell className="tabular">{pct(p.components?.detection)}</TableCell>
                <TableCell className="tabular">{pct(p.components?.evidence)}</TableCell>
                <TableCell className="tabular">{pct(p.components?.remediation)}</TableCell>
                <TableCell className="tabular">{pct(p.components?.calibration)}</TableCell>
                <TableCell className="tabular">{pct(p.components?.false_positive)}</TableCell>
                <TableCell className="tabular">{pct(p.components?.latency_reliability)}</TableCell>
                <TableCell className="font-mono tabular">{pct(p.composite)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>

      <Section n={6} title="Miner ranking">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Rank</TableHead>
              <TableHead>Persona</TableHead>
              <TableHead>Hotkey</TableHead>
              <TableHead>Mean composite</TableHead>
              <TableHead>Effective score</TableHead>
              <TableHead>Flags</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {demo.ranking.map((r) => (
              <TableRow key={r.hotkey}>
                <TableCell className="tabular">#{r.rank}</TableCell>
                <TableCell className="text-[11.5px] capitalize">{r.persona_id}</TableCell>
                <TableCell className="font-mono text-[10.5px]">{shortKey(r.hotkey, 8, 4)}</TableCell>
                <TableCell className="tabular">{r.mean_composite.toFixed(4)}</TableCell>
                <TableCell className="tabular">{r.effective_score.toFixed(4)}</TableCell>
                <TableCell className="text-[10.5px]">{r.suspicion_flags.join(", ") || "—"}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>

      <Section n={7} title="Prepared weight update">
        <p className="mb-2 text-[11px] text-muted">
          normalized to u16 weights (sum {demo.weights.total_u16.toLocaleString()}) from each miner&apos;s effective score
        </p>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Hotkey</TableHead>
              <TableHead>Effective score</TableHead>
              <TableHead>u16 weight</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {Object.entries(demo.weights.normalized).map(([hotkey, weight]) => (
              <TableRow key={hotkey}>
                <TableCell className="font-mono text-[10.5px]">{shortKey(hotkey, 8, 4)}</TableCell>
                <TableCell className="tabular">{demo.weights.ranking_input[hotkey]?.toFixed(4) ?? "—"}</TableCell>
                <TableCell className="tabular">{weight.toLocaleString()}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>

      <Section n={8} title="Chain transaction">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <ServiceStatusBadge status={demo.chain.simulated ? "simulated" : "available"} />
          <span className="text-[11px] text-muted">{demo.chain.note}</span>
        </div>
        {demo.chain.submission ? (
          <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-[11.5px] sm:grid-cols-4">
            <dt className="text-muted">Client</dt>
            <dd className="font-mono">{demo.chain.submission.chain_client}</dd>
            <dt className="text-muted">Netuid</dt>
            <dd className="tabular">{demo.chain.submission.netuid}</dd>
            <dt className="text-muted">Block</dt>
            <dd className="tabular">{demo.chain.submission.block ?? "—"}</dd>
            <dt className="text-muted">Tx hash</dt>
            <dd className="font-mono">{demo.chain.submission.tx_hash ?? "—"}</dd>
            <dt className="text-muted">Submitted at</dt>
            <dd>{utcStamp(demo.chain.submission.submitted_at)}</dd>
            <dt className="text-muted">Miners</dt>
            <dd className="tabular">{demo.chain.submission.participating_miners.length}</dd>
          </dl>
        ) : (
          <p className="text-[12px] text-muted">No submission was recorded.</p>
        )}
        <p className="mt-2 text-[11px] text-muted">
          Bittensor submission: <span className="font-medium">{demo.chain.bittensor_attempt.status}</span>
          {demo.chain.bittensor_attempt.reason ? ` — ${demo.chain.bittensor_attempt.reason}` : ""}
        </p>
        <p className="text-[11px] text-muted">
          Immediate resubmission: {demo.chain.second_attempt.reason ?? (demo.chain.second_attempt.submitted ? "submitted" : "skipped")}
        </p>
      </Section>

      <Section n={9} title="Remediation recommendation">
        <p className="text-[12px]">{demo.remediation.recommendation}</p>
        <p className="mt-1 text-[11px] text-muted">
          required actions from ground truth: {demo.remediation.replay.required_actions.join(", ") || "none"}
        </p>
      </Section>

      <Section n={10} title="Sandbox replay verdict">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <Badge
            className={
              demo.remediation.replay.verdict === "contained"
                ? "border-[color:var(--semantic-verified)]/40 text-[color:var(--semantic-verified)]"
                : "border-[color:var(--semantic-medium)]/40 text-[color:var(--semantic-medium)]"
            }
          >
            {demo.remediation.replay.verdict}
          </Badge>
          <span className="font-mono text-[11px] tabular">score {demo.remediation.replay.score.toFixed(3)}</span>
          <ServiceStatusBadge status={demo.remediation.sandbox.status} />
        </div>
        <p className="text-[11px] text-muted">{demo.remediation.sandbox.detail}</p>
        <p className="mt-1 text-[10.5px] text-muted">provider: {demo.remediation.replay.provider}</p>
        <p className="mt-2 text-[11.5px]">
          matched: {demo.remediation.replay.matched_actions.join(", ") || "—"} · missing: {demo.remediation.replay.missing_actions.join(", ") || "none"}
        </p>
        {demo.remediation.replay.reasons.length > 0 && (
          <ul className="mt-1 list-disc pl-5 text-[11px] text-muted">
            {demo.remediation.replay.reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        )}
      </Section>

      {best && (
        <p className="text-[11px] text-muted">
          Top-ranked miner: <span className="capitalize">{best.persona_id}</span> (effective {best.effective_score.toFixed(4)}).
        </p>
      )}
    </>
  );
}

export default function SignatureDemoPage() {
  const demo = useQuery({ queryKey: ["demo-run"], queryFn: () => fetchDemoRun(), retry: 0, staleTime: Infinity });

  return (
    <div>
      <PageHeader
        eyebrow="Research"
        title="Signature Demo"
        description="One controlled synthetic trace, five competing miner behaviors, the validator's real evaluation, prepared weights and a simulated chain submission, then a remediation replay."
      />
      <div className="mb-4 flex flex-wrap items-center gap-2 text-[11px] text-muted">
        <FlaskConical className="h-3.5 w-3.5" aria-hidden />
        Source: <span className="font-mono">{DEMO_RUN_URL}</span>
      </div>

      {demo.isPending && (
        <p className="flex items-center gap-2 text-[12px] text-muted">
          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden /> Loading demo run…
        </p>
      )}
      {demo.isError && (
        <Card>
          <CardContent className="py-4 text-[12px]">
            <p className="mb-1 font-medium">No demo run available</p>
            <p className="text-muted">{(demo.error as Error).message}</p>
          </CardContent>
        </Card>
      )}
      {demo.data && <Run demo={demo.data} />}
    </div>
  );
}
