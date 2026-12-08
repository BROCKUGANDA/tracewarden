/**
 * Signature-demo run loading and typing.
 *
 * The demo-run document is produced by scripts/demo/orchestrate.py (see
 * scripts/demo/README.md). It is fetched at runtime from, in order:
 *   1. NEXT_PUBLIC_DEMO_RUN_URL when set,
 *   2. /demo/demo-run.json (copy there with `--web-out apps/web/public/demo/demo-run.json`).
 *
 * Every service in the document carries an explicit status; the page renders
 * those labels verbatim and never upgrades a simulated value to live.
 */

export type ServiceStatus = "available" | "simulated" | "unavailable" | "unconfigured" | "not used";

export interface ComponentStatus {
  status: ServiceStatus;
  detail: string;
}

export interface DemoScoreComponents {
  detection: number;
  evidence: number;
  remediation: number;
  calibration: number;
  false_positive: number;
  latency_reliability: number;
}

export interface DemoEvidenceCheck {
  finding_id: string;
  status: string;
  valid_refs: number;
  missing_refs: string[];
  reasons: string[];
}

export interface DemoPersona {
  persona_id: string;
  hotkey: string;
  behavior: string;
  expected_signal: string;
  verdict: string;
  confidence: number | null;
  findings: number;
  response_id: string | null;
  latency_ms: number | null;
  evidence_verification: DemoEvidenceCheck[];
  evidence_score: number | null;
  components: DemoScoreComponents | null;
  composite: number | null;
  rounds: { rotation_id: string; composite: number; suspicion_flags: string[] }[];
  suspicion_flags: string[];
  errors: string[];
}

export interface DemoRun {
  meta: {
    generated_at: string;
    title: string;
    scenario: { source: string; scenario: string; seed: number | null; split?: string; fingerprint?: string };
    benchmark_version: string;
    scoring_version: string;
    netuid: number;
    validator_hotkey: string;
    scoring_weights: Record<string, number>;
    components: Record<string, ComponentStatus>;
    warnings: string[];
  };
  trace: {
    trace_id: string;
    schema_version: string;
    source_system: string;
    submitted_at: string;
    events: {
      event_id: string;
      parent_event_id: string | null;
      timestamp: string;
      actor: string;
      action: string;
      tool: string | null;
      resource: string | null;
      permission_context: string | null;
      execution_result: string;
    }[];
  };
  ground_truth: { malicious: boolean; categories: string[]; required_actions: string[] };
  suspicious_activity: {
    event_id: string;
    category: string;
    reason: string;
    actor: string;
    tool: string | null;
    action: string;
    resource: string | null;
    execution_result: string;
  }[];
  personas: DemoPersona[];
  ranking: {
    rank: number;
    persona_id: string;
    hotkey: string;
    mean_composite: number;
    effective_score: number;
    suspicion_flags: string[];
  }[];
  weights: { normalized: Record<string, number>; total_u16: number; ranking_input: Record<string, number> };
  chain: {
    client: string;
    simulated: boolean;
    note: string;
    submission: {
      submission_id: string;
      netuid: number;
      weights: Record<string, number>;
      submitted_at: string;
      block: number | null;
      tx_hash: string | null;
      participating_miners: string[];
      simulated: boolean;
      chain_client: string;
      note: string;
    } | null;
    bittensor_attempt: { status: string; reason: string | null };
    second_attempt: { submitted: boolean; reason: string | null };
    block: number;
  };
  remediation: {
    recommendation: string;
    actions: string[];
    replay: {
      provider: string;
      score: number;
      verdict: string;
      matched_actions: string[];
      missing_actions: string[];
      reasons: string[];
      required_actions: string[];
    };
    sandbox: ComponentStatus;
  };
}

export const DEMO_RUN_URL = process.env.NEXT_PUBLIC_DEMO_RUN_URL ?? "/demo/demo-run.json";

/** Minimal shape check: enough to fail loudly on an unrelated JSON file. */
export function isDemoRun(value: unknown): value is DemoRun {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.meta === "object" &&
    typeof v.trace === "object" &&
    Array.isArray(v.personas) &&
    Array.isArray(v.ranking) &&
    typeof v.weights === "object" &&
    typeof v.chain === "object"
  );
}

/** Fetch the demo run; throws with a readable message when it is absent. */
export async function fetchDemoRun(
  url = DEMO_RUN_URL,
  fetchImpl: typeof fetch = fetch,
): Promise<DemoRun> {
  const res = await fetchImpl(url, { headers: { Accept: "application/json" } });
  if (!res.ok) {
    throw new Error(`demo run not found at ${url} (${res.status}). Generate it with scripts/demo/orchestrate.py --web-out apps/web/public/demo/demo-run.json`);
  }
  const data: unknown = await res.json();
  if (!isDemoRun(data)) throw new Error(`${url} is not a demo-run document`);
  return data;
}
