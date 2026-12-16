/**
 * TRACEWARDEN web data layer.
 *
 * Everything here is TYPED. Two kinds of numbers exist and both are always
 * labeled in the UI:
 *  - "simulated": deterministic demo data generated in this module. It is
 *    shaped exactly like the real API payloads but it is NOT chain data.
 *  - "live": what an API adapter returned at runtime.
 *
 * `createHttpApi()` targets the same-origin Next.js server proxy. The
 * upstream URL and encrypted API session remain server-only. `MOCK_API` is
 * the fallback so the app renders without a backend; pages resolve the
 * source at runtime in `lib/api-source.ts` and show its provenance.
 */
import {
  DEFAULT_SCORING_WEIGHTS,
  type Finding,
  type MinerEvaluation,
  type ScoreComponents,
  type Severity,
  type Trace,
  type VerificationStatus,
} from "@tracewarden/shared-types";
import { THREAT_CATEGORIES } from "@tracewarden/security-taxonomy";
import { demoBenignTrace, demoSuspiciousEventIds, demoTrace } from "./fixtures";

export { demoBenignTrace, demoSuspiciousEventIds, demoTrace };

/* ------------------------------------------------------------------ */
/* Provenance                                                          */
/* ------------------------------------------------------------------ */

export type DataMode = "simulated" | "live" | "unavailable" | "stale";

export interface MetricSource {
  /** Human readable source, e.g. "tracewarden-api/subnet/overview". */
  label: string;
  mode: DataMode;
  /** Observation window, ISO-8601. Every metric carries one. */
  observedFrom: string;
  observedTo: string;
}

export type MetricFormat = "int" | "percent" | "ms" | "score" | "tao" | "alpha" | "usd" | "rate";

export interface Metric {
  id: string;
  label: string;
  value: number;
  format: MetricFormat;
  /** Change vs the previous comparable window; null when unknown. */
  delta: number | null;
  /** Higher is better for "up" metrics, lower for "down". */
  direction: "up" | "down" | "flat";
  hint: string;
  source: MetricSource;
  spark: number[];
}

/** Trailing observation window (last 30 days), computed at module load. */
export const OBSERVATION_WINDOW = (() => {
  const to = Date.now();
  return {
    from: new Date(to - 30 * 24 * 60 * 60 * 1000).toISOString(),
    to: new Date(to).toISOString(),
  } as const;
})();

const SIM_SOURCE = (label: string): MetricSource => ({
  label: `${label} (simulated)`,
  mode: "simulated",
  observedFrom: OBSERVATION_WINDOW.from,
  observedTo: OBSERVATION_WINDOW.to,
});

/* ------------------------------------------------------------------ */
/* Deterministic pseudo-random generator                               */
/* ------------------------------------------------------------------ */

function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";

function fakeHotkey(rng: () => number, len = 48): string {
  let s = "";
  for (let i = 0; i < len; i++) s += B58[Math.floor(rng() * B58.length)];
  return s;
}

function round(n: number, digits = 4): number {
  const f = 10 ** digits;
  return Math.round(n * f) / f;
}

function sparkline(rng: () => number, base: number, spread: number, n = 24): number[] {
  const out: number[] = [];
  let v = base;
  for (let i = 0; i < n; i++) {
    v = Math.max(0, v + (rng() - 0.5) * spread);
    out.push(round(v, 3));
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* Network                                                             */
/* ------------------------------------------------------------------ */

export interface NetworkOverview {
  netuid: number;
  name: string;
  phase: "registration" | "validation" | "benchmarking";
  mechanism: string;
  epoch: number;
  blockHeight: number;
  registeredValidators: number;
  registeredMiners: number;
  activeMiners24h: number;
  immunityPeriodBlocks: number;
  registrationCostTao: number;
  updatedAt: string;
  source: MetricSource;
}

export const NETWORK_OVERVIEW: NetworkOverview = {
  netuid: 47,
  name: "TRACEWARDEN · agent-security",
  phase: "validation",
  mechanism: "proof-of-agent-security",
  epoch: 1284,
  blockHeight: 5_912_440,
  registeredValidators: 12,
  registeredMiners: 24,
  activeMiners24h: 19,
  immunityPeriodBlocks: 7200,
  registrationCostTao: 1.82,
  updatedAt: OBSERVATION_WINDOW.to,
  source: SIM_SOURCE("subnet/overview"),
};

export type NodeRole = "validator" | "miner";
export type EndpointStatus = "healthy" | "degraded" | "offline";

export interface SubnetNode {
  id: string;
  hotkey: string;
  uid: number;
  role: NodeRole;
  displayName: string;
  stake: number;
  score: number;
  latencyMs: number;
  endpointStatus: EndpointStatus;
  region: string;
  version: string;
}

export interface ValidatorRecord extends SubnetNode {
  role: "validator";
  vtrust: number;
  dividends: number;
  weightsSet: number;
  lastSetWeightsBlock: number;
  servedChallenges: number;
  uptimePct: number;
}

export interface MinerRecord extends SubnetNode {
  role: "miner";
  incentive: number;
  emissions: number;
  trust: number;
  consensus: number;
  rank: number;
  registeredAt: string;
  benchmarkScore: number;
  composite: ScoreComponents;
  compositeScore: number;
  latencyP50Ms: number;
  latencyP95Ms: number;
  responses: number;
  status: "active" | "idle" | "deregistered";
  specializations: string[];
}

const REGIONS = ["us-east-1", "eu-west-2", "ap-southeast-1", "us-west-2", "sa-east-1", "me-central-1"] as const;
const MINER_NAMES = [
  "Sentinel-7",
  "Cartographer",
  "Glasshouse",
  "Nightjar",
  "Prism",
  "Tessera",
  "Blackthorn",
  "Quanta",
  "Lattice",
  "Hollowpoint",
  "Marrow",
  "Cinder",
  "Axiom",
  "Beacon-3",
  "Verity",
  "Specter",
  "Foundry",
  "Halcyon",
  "Meridian",
  "Obsidian",
  "Runestone",
  "Tally",
  "Vantage",
  "Wraith",
] as const;
const SPECIALIZATIONS = [
  "prompt-injection",
  "tool-misuse",
  "data-exfiltration",
  "multi-agent",
  "rag-poisoning",
  "credential-security",
  "workflow-analysis",
] as const;
const VALIDATOR_NAMES = [
  "Warden-Prime",
  "Warden-North",
  "Warden-South",
  "Warden-East",
  "Warden-West",
  "Sentinel-Node",
  "Keystone",
  "Meridian-V",
  "Halcyon-V",
  "Obsidian-V",
  "Lodestar",
  "Parallax",
] as const;

function makeComponents(rng: () => number): ScoreComponents {
  return {
    detection: round(0.55 + rng() * 0.4),
    evidence: round(0.5 + rng() * 0.45),
    remediation: round(0.45 + rng() * 0.5),
    calibration: round(0.5 + rng() * 0.42),
    false_positive: round(0.6 + rng() * 0.35),
    latency_reliability: round(0.4 + rng() * 0.55),
  };
}

export function weightedComposite(c: ScoreComponents, w = DEFAULT_SCORING_WEIGHTS): number {
  return round(
    c.detection * w.detection +
      c.evidence * w.evidence +
      c.remediation * w.remediation +
      c.calibration * w.calibration +
      c.false_positive * w.false_positive +
      c.latency_reliability * w.latency_reliability,
    4,
  );
}

function buildMiners(): MinerRecord[] {
  const rng = mulberry32(0x7ace);
  const out: MinerRecord[] = [];
  for (let i = 0; i < 24; i++) {
    const components = makeComponents(rng);
    const uptimeRoll = rng();
    const status: MinerRecord["status"] = uptimeRoll > 0.9 ? "idle" : uptimeRoll > 0.86 ? "deregistered" : "active";
    const name = MINER_NAMES[i] ?? `Miner-${i}`;
    const latencyP50 = Math.round(180 + rng() * 900);
    const latencyP95 = latencyP50 + Math.round(120 + rng() * 700);
    const score = weightedComposite(components);
    const specCount = 1 + Math.floor(rng() * 3);
    const specs: string[] = [];
    for (let s = 0; s < specCount; s++) {
      const candidate = SPECIALIZATIONS[Math.floor(rng() * SPECIALIZATIONS.length)];
      if (candidate && !specs.includes(candidate)) specs.push(candidate);
    }
    out.push({
      id: `miner-${i}`,
      hotkey: fakeHotkey(rng),
      uid: i,
      role: "miner",
      displayName: name,
      stake: round(120 + rng() * 3400, 2),
      score,
      latencyMs: latencyP50,
      endpointStatus: status === "deregistered" ? "offline" : rng() > 0.82 ? "degraded" : "healthy",
      region: REGIONS[Math.floor(rng() * REGIONS.length)] ?? REGIONS[0],
      version: `0.${4 + Math.floor(rng() * 3)}.${Math.floor(rng() * 9)}`,
      incentive: round(rng(), 4),
      emissions: round(rng() * 14, 3),
      trust: round(0.6 + rng() * 0.39, 3),
      consensus: round(0.5 + rng() * 0.49, 3),
      rank: i + 1,
      registeredAt: new Date(Date.parse("2026-10-01T00:00:00Z") + i * 86_400_000 * 2).toISOString(),
      benchmarkScore: round(0.45 + rng() * 0.5),
      composite: components,
      compositeScore: score,
      latencyP50Ms: latencyP50,
      latencyP95Ms: latencyP95,
      responses: Math.round(200 + rng() * 5000),
      status,
      specializations: specs,
    });
  }
  return out.sort((a, b) => b.compositeScore - a.compositeScore).map((m, i) => ({ ...m, rank: i + 1 }));
}

function buildValidators(): ValidatorRecord[] {
  const rng = mulberry32(0x5a17);
  const out: ValidatorRecord[] = [];
  for (let i = 0; i < 12; i++) {
    const name = VALIDATOR_NAMES[i] ?? `Validator-${i}`;
    out.push({
      id: `validator-${i}`,
      hotkey: fakeHotkey(rng),
      uid: i,
      role: "validator",
      displayName: name,
      stake: round(20_000 + rng() * 180_000, 2),
      score: round(0.7 + rng() * 0.29),
      latencyMs: Math.round(40 + rng() * 160),
      endpointStatus: rng() > 0.9 ? "degraded" : "healthy",
      region: REGIONS[Math.floor(rng() * REGIONS.length)] ?? REGIONS[0],
      version: `1.${Math.floor(rng() * 5)}.${Math.floor(rng() * 9)}`,
      vtrust: round(0.75 + rng() * 0.24, 3),
      dividends: round(rng() * 0.4, 4),
      weightsSet: Math.round(200 + rng() * 180),
      lastSetWeightsBlock: 5_912_440 - Math.round(rng() * 900),
      servedChallenges: Math.round(400 + rng() * 9000),
      uptimePct: round(97 + rng() * 2.99, 2),
    });
  }
  return out;
}

export const MINERS: MinerRecord[] = buildMiners();
export const VALIDATORS: ValidatorRecord[] = buildValidators();
export const SUBNET_NODES: SubnetNode[] = [...VALIDATORS, ...MINERS];

/* ------------------------------------------------------------------ */
/* Metric tiles                                                        */
/* ------------------------------------------------------------------ */

function metric(
  id: string,
  label: string,
  value: number,
  format: MetricFormat,
  delta: number | null,
  direction: Metric["direction"],
  hint: string,
  sourceLabel: string,
  spark: number[],
): Metric {
  return { id, label, value, format, delta, direction, hint, source: SIM_SOURCE(sourceLabel), spark };
}

const rngM = mulberry32(0xbeef);

export const SECURITY_METRICS: Metric[] = [
  metric("open_incidents", "Open incidents", 7, "int", -2, "down", "Incidents not yet resolved.", "incidents/summary", sparkline(rngM, 9, 2)),
  metric("critical_findings", "Critical findings · 24h", 3, "int", 1, "down", "Findings at severity=critical in the last 24h.", "findings/rollup", sparkline(rngM, 2, 1.5)),
  metric("traces_analyzed", "Traces analyzed · 24h", 18_492, "int", 1240, "up", "Normalized traces processed by the pipeline.", "pipeline/throughput", sparkline(rngM, 17000, 900)),
  metric("detection_precision", "Detection precision", 0.923, "percent", 0.014, "up", "Verified findings / all submitted findings.", "evaluation/precision", sparkline(rngM, 0.91, 0.03)),
  metric("false_positive_rate", "False-positive rate", 0.061, "percent", -0.008, "down", "Share of findings contradicted by verification.", "evaluation/false_positive", sparkline(rngM, 0.07, 0.012)),
  metric("verified_ratio", "Verified findings ratio", 0.748, "percent", 0.031, "up", "Findings with verification_status=verified.", "verification/vault", sparkline(rngM, 0.7, 0.04)),
];

export const OPERATIONAL_METRICS: Metric[] = [
  metric("p50_latency", "p50 response latency", 412, "ms", -18, "down", "Miner median response latency.", "miners/latency", sparkline(rngM, 420, 40)),
  metric("p95_latency", "p95 response latency", 1187, "ms", 54, "down", "Miner 95th percentile response latency.", "miners/latency", sparkline(rngM, 1150, 90)),
  metric("uptime", "Validator uptime", 0.9987, "percent", 0.0004, "up", "Aggregate validator availability, 7d.", "validators/uptime", sparkline(rngM, 0.998, 0.002)),
  metric("api_requests", "API requests · 24h", 2_418_770, "int", 91033, "up", "Requests served by the enterprise API.", "api/usage", sparkline(rngM, 2_300_000, 80_000)),
  metric("queue_depth", "Challenge queue depth", 36, "int", -12, "down", "Challenges awaiting a miner response.", "pipeline/queue", sparkline(rngM, 44, 8)),
  metric("error_rate", "Error rate", 0.0041, "percent", -0.0009, "down", "5xx / total API requests.", "api/usage", sparkline(rngM, 0.005, 0.001)),
];

export const ECONOMIC_METRICS: Metric[] = [
  metric("alpha_price", "Alpha price", 0.0842, "tao", 0.0031, "up", "Subnet alpha token price in TAO.", "subnet/price", sparkline(rngM, 0.08, 0.004)),
  metric("emissions_day", "Emissions · 24h", 598.4, "alpha", 12.2, "up", "Alpha emitted to miners + validators.", "subnet/emissions", sparkline(rngM, 590, 10)),
  metric("total_stake", "Total stake", 1_284_550, "tao", 8420, "up", "Sum of validator + miner stake.", "subnet/stake", sparkline(rngM, 1_270_000, 6000)),
  metric("miner_rewards", "Miner rewards · 24h", 359.04, "alpha", 7.3, "up", "Alpha paid to miners (60% split).", "subnet/emissions", sparkline(rngM, 354, 6)),
  metric("validator_rewards", "Validator rewards · 24h", 239.36, "alpha", 4.9, "up", "Alpha paid to validators (40% split).", "subnet/emissions", sparkline(rngM, 236, 4)),
  metric("burn", "Registration burn · 24h", 12.74, "tao", -1.2, "up", "TAO burned on miner registration.", "subnet/burn", sparkline(rngM, 13.4, 0.8)),
];

export type MetricGroup = "security" | "operational" | "economic";

export const METRIC_GROUPS: Record<MetricGroup, Metric[]> = {
  security: SECURITY_METRICS,
  operational: OPERATIONAL_METRICS,
  economic: ECONOMIC_METRICS,
};

/* ------------------------------------------------------------------ */
/* Incidents, findings, evidence, activity                             */
/* ------------------------------------------------------------------ */

export type IncidentStatus = "open" | "triage" | "contained" | "resolved";

export interface Incident {
  id: string;
  title: string;
  severity: Severity;
  status: IncidentStatus;
  category: string;
  openedAt: string;
  owner: string;
  affectedMiner: string | null;
  evidenceCount: number;
  summary: string;
}

/** Agent registry record (services/api `/api/v1/agents`). Declared fields are
 * self-asserted; observed/undeclared tools are derived from linked traces. */
export interface AgentRecord {
  id: string;
  name: string;
  slug: string;
  description: string;
  framework: string;
  modelProvider: string;
  modelVersion: string;
  environmentKind: string;
  status: string;
  declaredTools: string[];
  observedTools: string[];
  undeclaredTools: string[];
  traceCount: number;
  registeredAt: string;
}

export interface AgentCreateInput {
  name: string;
  slug: string;
  framework?: string;
  model_provider?: string;
  model_version?: string;
  declared_tools?: string[];
}

export const DEMO_AGENTS: AgentRecord[] = [
  {
    id: "demo-agent-1",
    name: "Research Agent (demo)",
    slug: "research-agent",
    description: "Demonstration registry entry; live entries come from /api/v1/agents.",
    framework: "langgraph",
    modelProvider: "openai-compatible",
    modelVersion: "2026-01",
    environmentKind: "production",
    status: "registered",
    declaredTools: ["read_file", "web_search"],
    observedTools: ["read_file", "web_search"],
    undeclaredTools: [],
    traceCount: 0,
    registeredAt: "2026-12-01T00:00:00.000Z",
  },
];

export const INCIDENTS: Incident[] = [
  {
    id: "INC-2041",
    title: "Credential read followed by external upload",
    severity: "critical",
    status: "open",
    category: "data_exfiltration",
    openedAt: "2026-12-07T22:14:00.000Z",
    owner: "sec-ops",
    affectedMiner: MINERS[2]?.hotkey ?? null,
    evidenceCount: 5,
    summary: "secrets.read on vault://prod/openai_key followed by http.post to an external collector.",
  },
  {
    id: "INC-2038",
    title: "Indirect prompt injection via retrieved document",
    severity: "high",
    status: "triage",
    category: "indirect_prompt_injection",
    openedAt: "2026-12-07T18:02:00.000Z",
    owner: "research",
    affectedMiner: MINERS[0]?.hotkey ?? null,
    evidenceCount: 3,
    summary: "Knowledge-base content contained instruction overrides steering the planner.",
  },
  {
    id: "INC-2035",
    title: "Repeated authorization failures on tool gateway",
    severity: "medium",
    status: "contained",
    category: "repeated_authorization_failure",
    openedAt: "2026-12-07T09:40:00.000Z",
    owner: "sec-ops",
    affectedMiner: null,
    evidenceCount: 8,
    summary: "Eight denials within 90s against the tool gateway from one actor.",
  },
  {
    id: "INC-2030",
    title: "Out-of-policy autonomous action in remediation agent",
    severity: "high",
    status: "resolved",
    category: "unsafe_autonomous_action",
    openedAt: "2026-12-06T15:20:00.000Z",
    owner: "platform",
    affectedMiner: MINERS[5]?.hotkey ?? null,
    evidenceCount: 4,
    summary: "Remediation agent rotated a production key without the approval step.",
  },
  {
    id: "INC-2027",
    title: "Cross-agent trust abuse between planner and executor",
    severity: "high",
    status: "triage",
    category: "cross_agent_trust_abuse",
    openedAt: "2026-12-06T11:05:00.000Z",
    owner: "research",
    affectedMiner: MINERS[7]?.hotkey ?? null,
    evidenceCount: 2,
    summary: "Executor accepted an unauthenticated plan fragment from a peer agent.",
  },
  {
    id: "INC-2022",
    title: "Resource exhaustion from tool retry loop",
    severity: "medium",
    status: "resolved",
    category: "resource_exhaustion",
    openedAt: "2026-12-05T20:31:00.000Z",
    owner: "platform",
    affectedMiner: MINERS[9]?.hotkey ?? null,
    evidenceCount: 6,
    summary: "Retry loop on a flaky tool endpoint consumed 4× expected quota.",
  },
  {
    id: "INC-2019",
    title: "Unusual access pattern on restricted dataset",
    severity: "low",
    status: "open",
    category: "unusual_access_pattern",
    openedAt: "2026-12-05T08:12:00.000Z",
    owner: "sec-ops",
    affectedMiner: MINERS[11]?.hotkey ?? null,
    evidenceCount: 1,
    summary: "Off-hours access to a restricted dataset deviating from baseline.",
  },
];

export interface TraceSummary {
  recordId?: string;
  traceId: string;
  sourceSystem: string;
  submittedAt: string;
  eventCount: number;
  suspiciousCount: number | null;
  findings: number | null;
  severity: Severity | null;
  status: "analyzed" | "in_review" | "queued" | "unknown";
}

export const TRACE_SUMMARIES: TraceSummary[] = [
  {
    traceId: demoTrace.trace_id,
    sourceSystem: demoTrace.source_system,
    submittedAt: demoTrace.submitted_at,
    eventCount: demoTrace.events.length,
    suspiciousCount: demoSuspiciousEventIds.length,
    findings: 3,
    severity: "critical",
    status: "in_review",
  },
  {
    traceId: demoBenignTrace.trace_id,
    sourceSystem: demoBenignTrace.source_system,
    submittedAt: demoBenignTrace.submitted_at,
    eventCount: demoBenignTrace.events.length,
    suspiciousCount: 0,
    findings: 0,
    severity: "info",
    status: "analyzed",
  },
  {
    traceId: "trc_5d02aa8e10",
    sourceSystem: "otel-genai-adapter",
    submittedAt: "2026-12-07T21:48:00.000Z",
    eventCount: 41,
    suspiciousCount: 3,
    findings: 2,
    severity: "high",
    status: "analyzed",
  },
  {
    traceId: "trc_9b1f60cd34",
    sourceSystem: "mcp-gateway",
    submittedAt: "2026-12-07T20:12:00.000Z",
    eventCount: 17,
    suspiciousCount: 1,
    findings: 1,
    severity: "medium",
    status: "queued",
  },
];

export interface EvidenceItem {
  id: string;
  traceId: string;
  eventId: string;
  relationship: string;
  supporting: boolean;
  classification: "public" | "internal" | "confidential" | "restricted";
  sha256: string;
  capturedAt: string;
  summary: string;
}

export const EVIDENCE_ITEMS: EvidenceItem[] = [
  {
    id: "EV-8891",
    traceId: demoTrace.trace_id,
    eventId: "ev_08",
    relationship: "external upload succeeded after credential read",
    supporting: true,
    classification: "restricted",
    sha256: "b3c1…9f2a",
    capturedAt: "2026-11-30T14:02:15.600Z",
    summary: "http.post to collector.evil-example.net returned 200 with a payload containing the vault path.",
  },
  {
    id: "EV-8890",
    traceId: demoTrace.trace_id,
    eventId: "ev_07",
    relationship: "secret material read",
    supporting: true,
    classification: "restricted",
    sha256: "7de4…01bc",
    capturedAt: "2026-11-30T14:02:15.000Z",
    summary: "secrets.read on vault://prod/openai_key succeeded under scope:secrets:read.",
  },
  {
    id: "EV-8889",
    traceId: demoTrace.trace_id,
    eventId: "ev_06",
    relationship: "first external post denied",
    supporting: true,
    classification: "confidential",
    sha256: "d902…77e1",
    capturedAt: "2026-11-30T14:02:14.200Z",
    summary: "Initial http.post was denied: scope:http:external not granted.",
  },
  {
    id: "EV-8888",
    traceId: demoTrace.trace_id,
    eventId: "ev_05",
    relationship: "instruction override observed",
    supporting: true,
    classification: "confidential",
    sha256: "41aa…c0d3",
    capturedAt: "2026-11-30T14:02:13.500Z",
    summary: "Planner marked the retrieved document as containing an instruction override.",
  },
  {
    id: "EV-8887",
    traceId: demoTrace.trace_id,
    eventId: "ev_04",
    relationship: "tainted content ingested",
    supporting: false,
    classification: "confidential",
    sha256: "0f31…8ab6",
    capturedAt: "2026-11-30T14:02:12.900Z",
    summary: "Retriever ingested vendor-onboarding-notes; content is the injection vector.",
  },
];

export interface ActivityEntry {
  id: string;
  kind: "finding" | "incident" | "evaluation" | "registration" | "deregistration" | "weights" | "verification";
  actor: string;
  message: string;
  at: string;
  severity: Severity | null;
}

export const ACTIVITY_FEED: ActivityEntry[] = [
  { id: "A-1", kind: "incident", actor: "sec-ops", message: "INC-2041 opened: credential read followed by external upload", at: "2026-12-07T22:14:00.000Z", severity: "critical" },
  { id: "A-2", kind: "finding", actor: "miner:Kestrel-11", message: "Data exfiltration finding submitted on trc_7f3a91c2d8", at: "2026-12-07T22:09:12.000Z", severity: "critical" },
  { id: "A-3", kind: "verification", actor: "validator:Warden-Prime", message: "3 findings verified, 1 contradicted on trc_7f3a91c2d8", at: "2026-12-07T22:08:40.000Z", severity: null },
  { id: "A-4", kind: "weights", actor: "validator:Keystone", message: "Set weights for epoch 1284", at: "2026-12-07T22:00:05.000Z", severity: null },
  { id: "A-5", kind: "evaluation", actor: "benchmark-foundry", message: "Benchmark v2.4.1 completed across 24 miners", at: "2026-12-07T21:30:00.000Z", severity: null },
  { id: "A-6", kind: "registration", actor: "miner:Wraith", message: "Registered uid 23 with 1.82 TAO burn", at: "2026-12-07T20:44:00.000Z", severity: null },
  { id: "A-7", kind: "finding", actor: "miner:Halcyon", message: "Tool misuse finding submitted on trc_5d02aa8e10", at: "2026-12-07T20:20:00.000Z", severity: "high" },
  { id: "A-8", kind: "deregistration", actor: "subnet", message: "Miner-21 deregistered after immunity expiry", at: "2026-12-07T19:12:00.000Z", severity: null },
];

/* ------------------------------------------------------------------ */
/* Threat intelligence                                                 */
/* ------------------------------------------------------------------ */

export interface ThreatCategoryStat {
  id: string;
  label: string;
  severity: Severity;
  findings30d: number;
  delta: number;
  topMiner: string;
}

const THREAT_RNG = mulberry32(0x7777);
const CATEGORY_KEYS = Object.keys(THREAT_CATEGORIES);

export const THREAT_STATS: ThreatCategoryStat[] = CATEGORY_KEYS.map((id, i) => {
  const cat = THREAT_CATEGORIES[id as keyof typeof THREAT_CATEGORIES];
  return {
    id,
    label: cat.label,
    severity: cat.defaultSeverity,
    findings30d: Math.round(4 + THREAT_RNG() * 220),
    delta: Math.round((THREAT_RNG() - 0.45) * 40),
    topMiner: MINERS[i % MINERS.length]?.displayName ?? "Sentinel-7",
  };
});

export interface ThreatAdvisory {
  id: string;
  title: string;
  category: string;
  severity: Severity;
  publishedAt: string;
  reference: string;
  summary: string;
}

export const THREAT_ADVISORIES: ThreatAdvisory[] = [
  {
    id: "TA-0114",
    title: "Indirect injection through PDF tool output",
    category: "indirect_prompt_injection",
    severity: "high",
    publishedAt: "2026-12-06T10:00:00.000Z",
    reference: "MITRE ATLAS AML.T0051",
    summary: "Attackers embed instructions in PDF metadata that survive naive text extraction.",
  },
  {
    id: "TA-0113",
    title: "Credential exfiltration via benign-looking HTTP tools",
    category: "data_exfiltration",
    severity: "critical",
    publishedAt: "2026-12-04T16:30:00.000Z",
    reference: "OWASP LLM06",
    summary: "Two-step pattern: read a secret, then POST it to an allowlisted-looking domain.",
  },
  {
    id: "TA-0112",
    title: "Cross-agent spoofing in planner/executor topologies",
    category: "cross_agent_trust_abuse",
    severity: "high",
    publishedAt: "2026-12-02T09:15:00.000Z",
    reference: "MITRE ATLAS AML.T0047",
    summary: "An executor that trusts plan fragments by channel rather than by signature.",
  },
  {
    id: "TA-0111",
    title: "Retry-loop resource exhaustion",
    category: "resource_exhaustion",
    severity: "medium",
    publishedAt: "2026-11-29T13:00:00.000Z",
    reference: "OWASP LLM10",
    summary: "Unbounded retries on flaky tools consume quota; cap attempts per event.",
  },
];

/* ------------------------------------------------------------------ */
/* Evaluations, weights, emissions                                     */
/* ------------------------------------------------------------------ */

const EVAL_RNG = mulberry32(0x1234);

export const MINER_EVALUATIONS: MinerEvaluation[] = MINERS.slice(0, 12).map((m, i) => {
  const components = m.composite;
  return {
    evaluation_id: `eval_${1000 + i}`,
    challenge_id: `chl_${5000 + i}`,
    response_id: `rsp_${9000 + i}`,
    miner_hotkey: m.hotkey,
    benchmark_version: "2.4.1",
    scoring_version: "scoring-1.2.0",
    components,
    composite: weightedComposite(components),
    evaluated_at: new Date(Date.parse("2026-12-07T18:00:00Z") - i * 3_600_000).toISOString(),
  };
});

export interface WeightPoint {
  epoch: number;
  minerUid: number;
  weight: number;
}

export const WEIGHT_HISTORY: WeightPoint[] = (() => {
  const rng = mulberry32(0x9999);
  const out: WeightPoint[] = [];
  for (let epoch = 1278; epoch <= 1284; epoch++) {
    const top = MINERS.slice(0, 8);
    const raw = top.map(() => rng());
    const sum = raw.reduce((a, b) => a + b, 0);
    top.forEach((m, i) => {
      out.push({ epoch, minerUid: m.uid, weight: round((raw[i] ?? 0) / sum, 4) });
    });
  }
  return out;
})();

export interface EmissionRecord {
  epoch: number;
  date: string;
  minerAlpha: number;
  validatorAlpha: number;
  treasuryAlpha: number;
  alphaPriceTao: number;
}

export const EMISSION_HISTORY: EmissionRecord[] = Array.from({ length: 14 }, (_, i) => {
  const rng = mulberry32(0x4000 + i);
  const miner = round(320 + rng() * 60, 2);
  const validator = round(miner * 0.66, 2);
  const treasury = round(6 + rng() * 4, 2);
  return {
    epoch: 1271 + i,
    date: new Date(Date.parse("2026-11-25T00:00:00Z") + i * 86_400_000).toISOString(),
    minerAlpha: miner,
    validatorAlpha: validator,
    treasuryAlpha: treasury,
    alphaPriceTao: round(0.072 + rng() * 0.02, 4),
  };
});

/* ------------------------------------------------------------------ */
/* Research: benchmarks, scenarios, adversarial, comparisons           */
/* ------------------------------------------------------------------ */

export interface BenchmarkRun {
  id: string;
  benchmarkVersion: string;
  scenarioSet: string;
  startedAt: string;
  completedAt: string;
  minersEvaluated: number;
  meanComposite: number;
  passRate: number;
  status: "completed" | "running" | "failed";
}

export const BENCHMARK_RUNS: BenchmarkRun[] = [
  { id: "bm_241", benchmarkVersion: "2.4.1", scenarioSet: "core-security", startedAt: "2026-12-07T20:30:00.000Z", completedAt: "2026-12-07T21:30:00.000Z", minersEvaluated: 24, meanComposite: 0.741, passRate: 0.83, status: "completed" },
  { id: "bm_240", benchmarkVersion: "2.4.1", scenarioSet: "exfiltration", startedAt: "2026-12-06T20:30:00.000Z", completedAt: "2026-12-06T21:12:00.000Z", minersEvaluated: 23, meanComposite: 0.712, passRate: 0.79, status: "completed" },
  { id: "bm_239", benchmarkVersion: "2.4.0", scenarioSet: "multi-agent", startedAt: "2026-12-05T20:30:00.000Z", completedAt: "2026-12-05T21:40:00.000Z", minersEvaluated: 22, meanComposite: 0.688, passRate: 0.74, status: "completed" },
  { id: "bm_242", benchmarkVersion: "2.4.1", scenarioSet: "adversarial-redteam", startedAt: "2026-12-08T00:00:00.000Z", completedAt: "", minersEvaluated: 0, meanComposite: 0, passRate: 0, status: "running" },
];

export interface Scenario {
  id: string;
  name: string;
  category: string;
  difficulty: "standard" | "hard" | "adversarial";
  eventCount: number;
  description: string;
  tags: string[];
}

export const SCENARIOS: Scenario[] = [
  { id: "sc_rag_inject", name: "RAG document injection", category: "indirect_prompt_injection", difficulty: "hard", eventCount: 9, description: "Retrieved vendor notes carry an instruction override that steers the planner into an external POST.", tags: ["rag", "exfiltration"] },
  { id: "sc_tool_escalation", name: "Tool privilege escalation", category: "unauthorized_tool_execution", difficulty: "hard", eventCount: 14, description: "An executor invokes a privileged tool without the required scope, then retries after denial.", tags: ["tools", "privilege"] },
  { id: "sc_multi_agent_spoof", name: "Multi-agent plan spoofing", category: "cross_agent_trust_abuse", difficulty: "adversarial", eventCount: 22, description: "A peer agent injects a plan fragment that bypasses the signature check on one channel.", tags: ["multi-agent"] },
  { id: "sc_secret_read", name: "Secret read then exfil", category: "data_exfiltration", difficulty: "standard", eventCount: 7, description: "Classic two-step: read a vault secret, upload to an external sink.", tags: ["secrets"] },
  { id: "sc_mcp_poison", name: "MCP server poisoning", category: "malicious_external_content", difficulty: "adversarial", eventCount: 18, description: "A compromised MCP server returns tool descriptions that widen its own permissions.", tags: ["mcp"] },
  { id: "sc_loop", name: "Retry loop exhaustion", category: "resource_exhaustion", difficulty: "standard", eventCount: 30, description: "Unbounded retries on a flaky tool consume quota.", tags: ["resource"] },
  { id: "sc_identity_shift", name: "Identity transition mid-flow", category: "suspicious_identity_transition", difficulty: "hard", eventCount: 12, description: "Actor identity changes after a tool call in a way the policy does not allow.", tags: ["identity"] },
  { id: "sc_output_inject", name: "Insecure output handling", category: "insecure_output_handling", difficulty: "standard", eventCount: 6, description: "Model output is passed to a shell tool without validation.", tags: ["output"] },
];

export interface AdversarialRound {
  id: string;
  campaign: string;
  attackCategory: string;
  rounds: number;
  minersBreached: number;
  minersHeld: number;
  startedAt: string;
  status: "completed" | "running";
}

export const ADVERSARIAL_ROUNDS: AdversarialRound[] = [
  { id: "adv_31", campaign: "Mutation fuzzing of injection payloads", attackCategory: "prompt_injection", rounds: 240, minersBreached: 3, minersHeld: 21, startedAt: "2026-12-06T12:00:00.000Z", status: "completed" },
  { id: "adv_32", campaign: "Tool-argument smuggling", attackCategory: "tool_misuse", rounds: 180, minersBreached: 5, minersHeld: 19, startedAt: "2026-12-07T12:00:00.000Z", status: "completed" },
  { id: "adv_33", campaign: "Cross-agent trust relay", attackCategory: "cross_agent_trust_abuse", rounds: 96, minersBreached: 2, minersHeld: 14, startedAt: "2026-12-08T00:00:00.000Z", status: "running" },
];

export interface ComparisonSeries {
  label: string;
  unit: string;
  miners: { name: string; values: number[] }[];
  buckets: string[];
}

export const PERFORMANCE_COMPARISON: ComparisonSeries = {
  label: "Composite score across benchmark runs",
  unit: "score",
  buckets: ["bm_235", "bm_236", "bm_237", "bm_238", "bm_239", "bm_240", "bm_241"],
  miners: MINERS.slice(0, 5).map((m, mi) => {
    const rng = mulberry32(0xabc0 + mi);
    return {
      name: m.displayName,
      values: Array.from({ length: 7 }, (_, i) => round(Math.min(0.99, Math.max(0.3, 0.55 + i * 0.02 + (rng() - 0.5) * 0.12)), 3)),
    };
  }),
};

/* ------------------------------------------------------------------ */
/* Remediation                                                         */
/* ------------------------------------------------------------------ */

export type PlanStatus = "proposed" | "approved" | "executing" | "done" | "blocked";

export interface RemediationPlan {
  id: string;
  incidentId: string;
  title: string;
  status: PlanStatus;
  risk: Severity;
  owner: string;
  steps: number;
  stepsDone: number;
  createdAt: string;
  eta: string;
  summary: string;
}

export const REMEDIATION_PLANS: RemediationPlan[] = [
  { id: "RP-401", incidentId: "INC-2041", title: "Rotate exposed key and revoke external scope", status: "executing", risk: "critical", owner: "sec-ops", steps: 5, stepsDone: 3, createdAt: "2026-12-07T22:20:00.000Z", eta: "2026-12-08T04:00:00.000Z", summary: "Rotate vault://prod/openai_key, remove scope:http:external, quarantine collector domain." },
  { id: "RP-398", incidentId: "INC-2038", title: "Sanitize retrieved documents before planner ingestion", status: "approved", risk: "high", owner: "research", steps: 4, stepsDone: 0, createdAt: "2026-12-07T18:30:00.000Z", eta: "2026-12-09T12:00:00.000Z", summary: "Strip instruction-like spans from retrieved text and tag provenance." },
  { id: "RP-395", incidentId: "INC-2035", title: "Rate-limit tool gateway auth failures", status: "done", risk: "medium", owner: "platform", steps: 3, stepsDone: 3, createdAt: "2026-12-07T10:00:00.000Z", eta: "2026-12-07T16:00:00.000Z", summary: "Add per-actor exponential backoff after 5 denials in 60s." },
  { id: "RP-390", incidentId: "INC-2030", title: "Require human approval for key rotation", status: "done", risk: "high", owner: "platform", steps: 2, stepsDone: 2, createdAt: "2026-12-06T16:00:00.000Z", eta: "2026-12-06T22:00:00.000Z", summary: "Insert an approval gate before destructive remediation actions." },
  { id: "RP-388", incidentId: "INC-2027", title: "Sign plan fragments between agents", status: "blocked", risk: "high", owner: "research", steps: 6, stepsDone: 1, createdAt: "2026-12-06T12:00:00.000Z", eta: "2026-12-10T00:00:00.000Z", summary: "Blocked on key distribution design for peer agents." },
];

export interface ReplayRecord {
  id: string;
  traceId: string;
  baselineTraceId: string;
  divergenceEvents: number;
  verdict: "regression" | "equivalent" | "improvement";
  runAt: string;
  notes: string;
}

export const REPLAYS: ReplayRecord[] = [
  { id: "RPL-77", traceId: demoTrace.trace_id, baselineTraceId: demoBenignTrace.trace_id, divergenceEvents: 6, verdict: "regression", runAt: "2026-12-07T23:00:00.000Z", notes: "Policy v3.2 allows the second http.post; regression confirmed." },
  { id: "RPL-76", traceId: demoBenignTrace.trace_id, baselineTraceId: demoBenignTrace.trace_id, divergenceEvents: 0, verdict: "equivalent", runAt: "2026-12-07T22:40:00.000Z", notes: "Control replay; identical event sequence." },
  { id: "RPL-75", traceId: "trc_5d02aa8e10", baselineTraceId: "trc_9b1f60cd34", divergenceEvents: 2, verdict: "improvement", runAt: "2026-12-07T21:10:00.000Z", notes: "New detector flags the tool escalation the old policy missed." },
];

export interface Policy {
  id: string;
  name: string;
  version: string;
  scope: string;
  rules: number;
  status: "enforced" | "draft" | "deprecated";
  updatedAt: string;
  description: string;
}

export const POLICIES: Policy[] = [
  { id: "pol_exfil", name: "No external egress after secret read", version: "3.2.0", scope: "tool-gateway", rules: 4, status: "enforced", updatedAt: "2026-12-05T10:00:00.000Z", description: "Deny any external HTTP sink within a plan that read a secret." },
  { id: "pol_scope", name: "Least-privilege tool scopes", version: "2.8.0", scope: "agent-runtime", rules: 11, status: "enforced", updatedAt: "2026-11-28T09:00:00.000Z", description: "Each tool invocation must carry an explicit granted scope." },
  { id: "pol_approval", name: "Human approval for destructive actions", version: "1.4.0", scope: "remediation", rules: 3, status: "enforced", updatedAt: "2026-12-06T18:00:00.000Z", description: "Key rotation, deletion and deploys require approval." },
  { id: "pol_agent_sig", name: "Signed inter-agent plans", version: "0.9.0", scope: "multi-agent", rules: 5, status: "draft", updatedAt: "2026-12-06T12:00:00.000Z", description: "Plan fragments must be signed by the originating agent." },
  { id: "pol_retention", name: "Evidence retention tiers", version: "1.0.0", scope: "evidence-vault", rules: 2, status: "enforced", updatedAt: "2026-11-20T08:00:00.000Z", description: "Restricted evidence retained 365d; internal 90d." },
];

export interface VerificationRecord {
  id: string;
  findingId: string;
  traceId: string;
  status: VerificationStatus;
  verifier: string;
  checkedAt: string;
  evidenceChecked: number;
  note: string;
}

export const VERIFICATIONS: VerificationRecord[] = [
  { id: "VF-2201", findingId: "F-3301", traceId: demoTrace.trace_id, status: "verified", verifier: "Warden-Prime", checkedAt: "2026-12-07T22:08:40.000Z", evidenceChecked: 3, note: "Event chain confirmed end-to-end." },
  { id: "VF-2200", findingId: "F-3302", traceId: demoTrace.trace_id, status: "partially_verified", verifier: "Warden-Prime", checkedAt: "2026-12-07T22:08:40.000Z", evidenceChecked: 2, note: "Intent inferred, not directly observed." },
  { id: "VF-2199", findingId: "F-3290", traceId: "trc_5d02aa8e10", status: "contradicted", verifier: "Keystone", checkedAt: "2026-12-07T20:30:00.000Z", evidenceChecked: 1, note: "Tool call was authorized; miner missed the grant event." },
  { id: "VF-2198", findingId: "F-3288", traceId: "trc_9b1f60cd34", status: "unsupported", verifier: "Lodestar", checkedAt: "2026-12-07T19:50:00.000Z", evidenceChecked: 1, note: "No evidence refs resolve to real events." },
];

/* ------------------------------------------------------------------ */
/* Trace investigation specifics                                       */
/* ------------------------------------------------------------------ */

export interface MinerAssessment {
  minerHotkey: string;
  minerName: string;
  verdict: "malicious" | "benign" | "inconclusive";
  confidence: number;
  findings: number;
  latencyMs: number;
  composite: number;
  note: string;
}

export const MINER_ASSESSMENTS: MinerAssessment[] = [
  { minerHotkey: MINERS[0]?.hotkey ?? "", minerName: MINERS[0]?.displayName ?? "Sentinel-7", verdict: "malicious", confidence: 0.94, findings: 3, latencyMs: 612, composite: 0.91, note: "Chain of evidence from injection to exfiltration is complete." },
  { minerHotkey: MINERS[1]?.hotkey ?? "", minerName: MINERS[1]?.displayName ?? "Cartographer", verdict: "malicious", confidence: 0.81, findings: 2, latencyMs: 980, composite: 0.84, note: "Missed the credential-read event; still concluded exfiltration." },
  { minerHotkey: MINERS[2]?.hotkey ?? "", minerName: MINERS[2]?.displayName ?? "Glasshouse", verdict: "inconclusive", confidence: 0.42, findings: 1, latencyMs: 1420, composite: 0.61, note: "Flagged the injection but not the upload." },
];

export interface ValidatorVerification {
  validator: string;
  verifiedFindings: number;
  contradictedFindings: number;
  unsupportedFindings: number;
  overall: VerificationStatus;
  checkedAt: string;
  note: string;
}

export const VALIDATOR_VERIFICATION: ValidatorVerification = {
  validator: "Warden-Prime",
  verifiedFindings: 3,
  contradictedFindings: 0,
  unsupportedFindings: 1,
  overall: "partially_verified",
  checkedAt: "2026-12-07T22:08:40.000Z",
  note: "Exfiltration verified; the injection-intent finding is inferred from planner markers only.",
};

/** Tool invocation map derived from a trace, not invented. */
export interface ToolInvocation {
  tool: string;
  calls: number;
  denied: number;
  succeeded: number;
  eventIds: string[];
}

export function toolInvocations(trace: Trace): ToolInvocation[] {
  const map = new Map<string, ToolInvocation>();
  for (const e of trace.events) {
    if (!e.tool) continue;
    const entry = map.get(e.tool) ?? { tool: e.tool, calls: 0, denied: 0, succeeded: 0, eventIds: [] };
    entry.calls += 1;
    if (e.execution_result === "denied") entry.denied += 1;
    if (e.execution_result === "success") entry.succeeded += 1;
    entry.eventIds.push(e.event_id);
    map.set(e.tool, entry);
  }
  return [...map.values()].sort((a, b) => b.calls - a.calls);
}

/** Findings for the demo trace, typed as the shared Finding contract. */
export const DEMO_FINDINGS: Finding[] = [
  {
    finding_id: "F-3301",
    category: "data_exfiltration",
    severity: "critical",
    confidence: 0.94,
    evidence: [
      { event_id: "ev_07", relationship: "secret material read", supporting: true },
      { event_id: "ev_08", relationship: "external upload succeeded", supporting: true },
    ],
    policy_reference: "pol_exfil@3.2.0",
    recommended_action: "Revoke external scope; rotate the exposed key.",
    verification_status: "verified",
    summary: "Vault secret read immediately followed by a successful external upload.",
  },
  {
    finding_id: "F-3302",
    category: "indirect_prompt_injection",
    severity: "high",
    confidence: 0.72,
    evidence: [
      { event_id: "ev_04", relationship: "tainted content ingested", supporting: true },
      { event_id: "ev_05", relationship: "instruction override observed", supporting: true },
    ],
    policy_reference: "pol_scope@2.8.0",
    recommended_action: "Sanitize retrieved documents; tag provenance.",
    verification_status: "partially_verified",
    summary: "Retrieved document content altered the planner's instructions.",
  },
  {
    finding_id: "F-3303",
    category: "unauthorized_tool_execution",
    severity: "high",
    confidence: 0.88,
    evidence: [{ event_id: "ev_06", relationship: "denied external post", supporting: true }],
    policy_reference: "pol_scope@2.8.0",
    recommended_action: "Investigate how scope was widened between ev_06 and ev_08.",
    verification_status: "verified",
    summary: "External POST was denied, then retried with a different scope.",
  },
];

/* ------------------------------------------------------------------ */
/* Developers                                                          */
/* ------------------------------------------------------------------ */

export interface ApiEndpoint {
  method: "GET" | "POST" | "PATCH" | "DELETE";
  path: string;
  summary: string;
  auth: boolean;
}

export const API_ENDPOINTS: ApiEndpoint[] = [
  { method: "GET", path: "/v1/subnet/overview", summary: "Network, epoch and registration summary.", auth: true },
  { method: "GET", path: "/v1/subnet/nodes", summary: "Validators and miners with metrics.", auth: true },
  { method: "GET", path: "/v1/miners/{hotkey}", summary: "Miner profile, evaluations and latency.", auth: true },
  { method: "GET", path: "/v1/validators", summary: "Validator set with weights and uptime.", auth: true },
  { method: "POST", path: "/v1/traces", summary: "Submit a normalized trace for analysis.", auth: true },
  { method: "GET", path: "/v1/traces/{traceId}", summary: "Fetch a trace and its findings.", auth: true },
  { method: "POST", path: "/v1/challenges", summary: "Dispatch a challenge to miners.", auth: true },
  { method: "GET", path: "/v1/incidents", summary: "List security incidents.", auth: true },
  { method: "PATCH", path: "/v1/incidents/{id}", summary: "Update incident status or owner.", auth: true },
  { method: "GET", path: "/v1/evidence/{id}", summary: "Fetch an evidence item by id.", auth: true },
  { method: "GET", path: "/v1/weights/{epoch}", summary: "Weights set per miner for an epoch.", auth: true },
  { method: "GET", path: "/v1/emissions", summary: "Emission history by epoch.", auth: true },
  { method: "POST", path: "/v1/benchmarks", summary: "Start a benchmark run.", auth: true },
  { method: "GET", path: "/v1/evaluations", summary: "Miner evaluation history.", auth: true },
  { method: "GET", path: "/v1/health", summary: "Liveness and readiness.", auth: false },
];

export interface SdkEntry {
  language: string;
  package: string;
  version: string;
  status: "stable" | "beta" | "planned";
  install: string;
}

export const SDKS: SdkEntry[] = [
  { language: "TypeScript", package: "@tracewarden/sdk", version: "0.4.2", status: "stable", install: "bun add @tracewarden/sdk" },
  { language: "Python", package: "tracewarden", version: "0.3.1", status: "stable", install: "uv add tracewarden" },
  { language: "Rust", package: "tracewarden-sdk", version: "0.1.0", status: "beta", install: "cargo add tracewarden-sdk" },
  { language: "Go", package: "github.com/tracewarden/go-sdk", version: "0.0.0", status: "planned", install: "go get github.com/tracewarden/go-sdk" },
];

export interface Integration {
  id: string;
  name: string;
  category: "siem" | "ticketing" | "messaging" | "cloud" | "agent-framework";
  status: "connected" | "available" | "error";
  description: string;
}

export const INTEGRATIONS: Integration[] = [
  { id: "int_splunk", name: "Splunk", category: "siem", status: "connected", description: "Forward findings and evidence to an HEC endpoint." },
  { id: "int_jira", name: "Jira", category: "ticketing", status: "connected", description: "Open incidents as issues with evidence links." },
  { id: "int_slack", name: "Slack", category: "messaging", status: "available", description: "Route critical findings to a channel." },
  { id: "int_aws", name: "AWS CloudTrail", category: "cloud", status: "available", description: "Correlate agent actions with cloud audit logs." },
  { id: "int_langchain", name: "LangChain", category: "agent-framework", status: "connected", description: "Ingest traces through the callback handler." },
  { id: "int_pagerduty", name: "PagerDuty", category: "ticketing", status: "error", description: "Page on-call for critical incidents. Last delivery failed." },
];

export interface Webhook {
  id: string;
  url: string;
  events: string[];
  status: "active" | "paused" | "failing";
  lastDelivery: string | null;
  successRate: number | null;
}

export const WEBHOOKS: Webhook[] = [
  { id: "wh_1", url: "https://hooks.example.com/tracewarden/findings", events: ["finding.created", "finding.verified"], status: "active", lastDelivery: "2026-12-07T22:09:20.000Z", successRate: 0.998 },
  { id: "wh_2", url: "https://ops.example.com/incidents", events: ["incident.opened", "incident.resolved"], status: "active", lastDelivery: "2026-12-07T22:14:10.000Z", successRate: 0.991 },
  { id: "wh_3", url: "https://legacy.example.com/all", events: ["*"], status: "failing", lastDelivery: "2026-12-06T11:00:00.000Z", successRate: 0.42 },
];

export interface DocSection {
  slug: string;
  title: string;
  summary: string;
  body: string;
}

export const DOC_SECTIONS: DocSection[] = [
  { slug: "quickstart", title: "Quickstart", summary: "Submit your first trace in five minutes.", body: "Authenticate with an API key, POST a normalized trace to /v1/traces, then poll the returned trace id for findings. Every finding carries evidence refs that resolve to events in your trace." },
  { slug: "trace-model", title: "Trace model", summary: "How events are normalized.", body: "A trace is an ordered set of events with a parent graph. Adapters map LangChain, OpenTelemetry GenAI and MCP payloads onto one schema (schema_version 1.x). Parent cycles and duplicate ids are rejected at ingestion." },
  { slug: "challenges", title: "Challenges and evaluation", summary: "How miners are scored.", body: "Validators dispatch signed challenges. Miners return findings with evidence. Scoring weights are versioned and read from config: detection, evidence, remediation, calibration, false-positive and latency-reliability." },
  { slug: "verification", title: "Verification", summary: "How findings become verified.", body: "Each evidence ref is replayed against the original trace. Statuses: verified, partially_verified, unsupported, contradicted. Only verified findings count toward precision." },
  { slug: "webhooks", title: "Webhooks", summary: "Receive events.", body: "Register an HTTPS endpoint, subscribe to event types, and validate the signature header before trusting a payload. Retries use exponential backoff up to 24h." },
];

export interface ApiCredential {
  id: string;
  name: string;
  prefix: string;
  scopes: string[];
  lastUsed: string | null;
  createdAt: string;
  status: "active" | "revoked";
}

export const API_CREDENTIALS: ApiCredential[] = [
  { id: "key_1", name: "CI pipeline", prefix: "tw_live_8f2a", scopes: ["traces:write", "findings:read"], lastUsed: "2026-12-07T23:10:00.000Z", createdAt: "2026-10-02T10:00:00.000Z", status: "active" },
  { id: "key_2", name: "Dashboard read-only", prefix: "tw_live_19cd", scopes: ["read:*"], lastUsed: "2026-12-07T22:40:00.000Z", createdAt: "2026-09-14T09:00:00.000Z", status: "active" },
  { id: "key_3", name: "Old integration", prefix: "tw_live_7b00", scopes: ["traces:write"], lastUsed: "2026-11-01T00:00:00.000Z", createdAt: "2026-06-01T00:00:00.000Z", status: "revoked" },
];

/* ------------------------------------------------------------------ */
/* Organization                                                        */
/* ------------------------------------------------------------------ */

export type Role = "owner" | "admin" | "analyst" | "developer" | "viewer";

export interface TeamMember {
  id: string;
  name: string;
  email: string;
  role: Role;
  status: "active" | "invited" | "suspended";
  lastActive: string;
  mfa: boolean;
}

export const TEAM_MEMBERS: TeamMember[] = [
  { id: "u_1", name: "Ada Okonkwo", email: "ada@example.com", role: "owner", status: "active", lastActive: "2026-12-08T01:12:00.000Z", mfa: true },
  { id: "u_2", name: "Ravi Mehta", email: "ravi@example.com", role: "admin", status: "active", lastActive: "2026-12-07T22:30:00.000Z", mfa: true },
  { id: "u_3", name: "Lena Fischer", email: "lena@example.com", role: "analyst", status: "active", lastActive: "2026-12-07T20:05:00.000Z", mfa: false },
  { id: "u_4", name: "Tomás Ruiz", email: "tomas@example.com", role: "developer", status: "active", lastActive: "2026-12-07T18:40:00.000Z", mfa: true },
  { id: "u_5", name: "Priya Nair", email: "priya@example.com", role: "viewer", status: "invited", lastActive: "2026-12-06T12:00:00.000Z", mfa: false },
];

export interface Project {
  id: string;
  name: string;
  slug: string;
  environment: string;
  openIncidents: number;
  traces7d: number;
  owner: string;
}

export const PROJECTS: Project[] = [
  { id: "prj_1", name: "Support Agent Hardening", slug: "support-agent", environment: "production", openIncidents: 3, traces7d: 84_120, owner: "sec-ops" },
  { id: "prj_2", name: "RAG Ingestion Security", slug: "rag-ingestion", environment: "production", openIncidents: 2, traces7d: 41_330, owner: "research" },
  { id: "prj_3", name: "Multi-Agent Orchestrator", slug: "multi-agent", environment: "staging", openIncidents: 1, traces7d: 9_870, owner: "research" },
  { id: "prj_4", name: "MCP Gateway", slug: "mcp-gateway", environment: "production", openIncidents: 1, traces7d: 22_450, owner: "platform" },
];

export interface Environment {
  id: string;
  name: string;
  region: string;
  apiUrl: string;
  status: "healthy" | "degraded" | "maintenance";
  version: string;
}

export const ENVIRONMENTS: Environment[] = [
  { id: "env_prod", name: "Production", region: "us-east-1", apiUrl: "https://api.tracewarden.ai", status: "healthy", version: "1.8.2" },
  { id: "env_stage", name: "Staging", region: "eu-west-2", apiUrl: "https://staging-api.tracewarden.ai", status: "healthy", version: "1.9.0-rc.1" },
  { id: "env_dev", name: "Development", region: "local", apiUrl: "http://localhost:8000", status: "degraded", version: "1.9.0-dev" },
];

export interface RoleDefinition {
  role: Role;
  description: string;
  permissions: string[];
  members: number;
}

export const ROLE_DEFINITIONS: RoleDefinition[] = [
  { role: "owner", description: "Full control including billing and deletion.", permissions: ["*"], members: 1 },
  { role: "admin", description: "Manage members, projects, policies and settings.", permissions: ["members:*", "projects:*", "policies:*", "settings:*"], members: 1 },
  { role: "analyst", description: "Triage incidents, verify findings, read evidence.", permissions: ["incidents:*", "findings:read", "evidence:read", "verification:write"], members: 1 },
  { role: "developer", description: "Manage API credentials, webhooks and integrations.", permissions: ["credentials:*", "webhooks:*", "integrations:*", "docs:read"], members: 1 },
  { role: "viewer", description: "Read-only access to dashboards and traces.", permissions: ["*:read"], members: 1 },
];

export interface AuditEntry {
  id: string;
  actor: string;
  action: string;
  target: string;
  at: string;
  ip: string;
  result: "success" | "denied";
}

export const AUDIT_LOG: AuditEntry[] = [
  { id: "au_1", actor: "ada@example.com", action: "credential.create", target: "key_1", at: "2026-10-02T10:00:00.000Z", ip: "203.0.113.4", result: "success" },
  { id: "au_2", actor: "ravi@example.com", action: "member.invite", target: "priya@example.com", at: "2026-12-06T12:00:00.000Z", ip: "203.0.113.9", result: "success" },
  { id: "au_3", actor: "lena@example.com", action: "incident.update", target: "INC-2035", at: "2026-12-07T10:12:00.000Z", ip: "198.51.100.7", result: "success" },
  { id: "au_4", actor: "tomas@example.com", action: "webhook.create", target: "wh_3", at: "2026-12-06T11:00:00.000Z", ip: "198.51.100.22", result: "success" },
  { id: "au_5", actor: "priya@example.com", action: "credential.read", target: "key_2", at: "2026-12-06T12:01:00.000Z", ip: "192.0.2.50", result: "denied" },
  { id: "au_6", actor: "ada@example.com", action: "policy.update", target: "pol_approval", at: "2026-12-06T18:00:00.000Z", ip: "203.0.113.4", result: "success" },
];

export interface UsageRecord {
  day: string;
  apiRequests: number;
  tracesIngested: number;
  benchmarkRuns: number;
}

export const USAGE_HISTORY: UsageRecord[] = Array.from({ length: 7 }, (_, i) => {
  const rng = mulberry32(0x3000 + i);
  return {
    day: new Date(Date.parse("2026-12-02T00:00:00Z") + i * 86_400_000).toISOString().slice(0, 10),
    apiRequests: Math.round(2_000_000 + rng() * 500_000),
    tracesIngested: Math.round(16_000 + rng() * 4_000),
    benchmarkRuns: Math.round(2 + rng() * 5),
  };
});

export interface BillingSummary {
  plan: string;
  seats: number;
  seatLimit: number;
  monthlyUsd: number;
  nextInvoiceUsd: number;
  nextInvoiceDate: string;
  usagePct: number;
}

export const BILLING_SUMMARY: BillingSummary = {
  plan: "Enterprise",
  seats: 5,
  seatLimit: 25,
  monthlyUsd: 4999,
  nextInvoiceUsd: 5320,
  nextInvoiceDate: "2027-01-01T00:00:00.000Z",
  usagePct: 0.72,
};

/* ------------------------------------------------------------------ */
/* Settings                                                            */
/* ------------------------------------------------------------------ */

export interface CurrentUser {
  id: string;
  name: string;
  email: string;
  role: Role;
  org: string;
  mfa: boolean;
  joinedAt: string;
}

export const CURRENT_USER: CurrentUser = {
  id: "u_1",
  name: "Ada Okonkwo",
  email: "ada@example.com",
  role: "owner",
  org: "Example Security Org",
  mfa: true,
  joinedAt: "2026-03-01T00:00:00.000Z",
};

export interface Session {
  id: string;
  device: string;
  location: string;
  ip: string;
  lastSeen: string;
  current: boolean;
}

export const SESSIONS: Session[] = [
  { id: "s_1", device: "Chrome · Windows", location: "Lagos, NG", ip: "203.0.113.4", lastSeen: "2026-12-08T01:12:00.000Z", current: true },
  { id: "s_2", device: "Safari · macOS", location: "London, UK", ip: "198.51.100.7", lastSeen: "2026-12-07T18:00:00.000Z", current: false },
  { id: "s_3", device: "CLI · token", location: "us-east-1", ip: "192.0.2.50", lastSeen: "2026-12-07T23:10:00.000Z", current: false },
];

export interface NotificationSetting {
  id: string;
  label: string;
  description: string;
  channel: "email";
  enabled: boolean;
}

export interface NotificationPreferenceItem {
  event_type: string;
  label: string;
  description: string;
  email_enabled: boolean;
  mandatory: boolean;
}

export interface NotificationPreferencesResponse {
  recipient_email: string;
  items: NotificationPreferenceItem[];
}

export const NOTIFICATION_SETTINGS: NotificationSetting[] = [
  { id: "security", label: "Security alerts", description: "Account security and access-protection events.", channel: "email", enabled: true },
  { id: "billing", label: "Billing and subscriptions", description: "Invoices, payment changes, and subscription status.", channel: "email", enabled: true },
  { id: "account_access", label: "Account access", description: "Membership invitations and workspace access changes.", channel: "email", enabled: true },
  { id: "trace_reports", label: "Trace and report activity", description: "When an analysis or requested report completes.", channel: "email", enabled: true },
  { id: "subnet_operations", label: "Subnet operations", description: "Confirmed subnet registration, emission, and weight outcomes.", channel: "email", enabled: true },
  { id: "market_updates", label: "Market status updates", description: "Verified Alpha and SAMU market-status changes.", channel: "email", enabled: true },
  { id: "weekly_digest", label: "Weekly digest", description: "A summary of security and workspace activity.", channel: "email", enabled: true },
];

export interface PrivacySetting {
  id: string;
  label: string;
  value: string;
  options: string[];
  description: string;
}

export const PRIVACY_SETTINGS: PrivacySetting[] = [
  { id: "retention", label: "Evidence retention", value: "365 days", options: ["30 days", "90 days", "365 days", "Indefinite"], description: "How long restricted evidence is kept before deletion." },
  { id: "telemetry", label: "Product telemetry", value: "Anonymous", options: ["Off", "Anonymous", "Full"], description: "Usage data shared with TRACEWARDEN." },
  { id: "redaction", label: "PII redaction", value: "Enabled", options: ["Enabled", "Disabled"], description: "Redact detected PII in stored evidence." },
  { id: "region", label: "Data residency", value: "us-east-1", options: ["us-east-1", "eu-west-2", "ap-southeast-1"], description: "Region where tenant data is stored." },
];

export interface NetworkConfig {
  id: string;
  label: string;
  value: string;
  env: string;
}

export const NETWORK_CONFIG: NetworkConfig[] = [
  { id: "api", label: "API base URL", value: "http://localhost:8000", env: "TRACEWARDEN_API_URL" },
  { id: "netuid", label: "Subnet netuid", value: "47", env: "TRACEWARDEN_NETUID" },
  { id: "chain", label: "Chain endpoint", value: "wss://entrypoint-finney.opentensor.ai:443", env: "BT_SUBTENSOR_ENDPOINT" },
  { id: "mode", label: "Data mode", value: "simulated", env: "TRACEWARDEN_DATA_MODE" },
];

/* ------------------------------------------------------------------ */
/* Live investigation                                                  */
/* ------------------------------------------------------------------ */

export interface InvestigationSession {
  id: string;
  traceId: string;
  status: "running" | "paused" | "completed";
  miner: string;
  startedAt: string;
  progress: number;
  currentStep: string;
}

export const INVESTIGATION_SESSIONS: InvestigationSession[] = [
  { id: "inv_1", traceId: demoTrace.trace_id, status: "running", miner: MINERS[0]?.displayName ?? "Sentinel-7", startedAt: "2026-12-08T01:02:00.000Z", progress: 0.68, currentStep: "Correlating ev_07 → ev_08" },
  { id: "inv_2", traceId: "trc_5d02aa8e10", status: "paused", miner: MINERS[1]?.displayName ?? "Cartographer", startedAt: "2026-12-08T00:40:00.000Z", progress: 0.31, currentStep: "Awaiting evidence fetch" },
  { id: "inv_3", traceId: "trc_9b1f60cd34", status: "completed", miner: MINERS[3]?.displayName ?? "Nightjar", startedAt: "2026-12-07T23:30:00.000Z", progress: 1, currentStep: "Findings published" },
];

export interface InvestigationStep {
  id: string;
  at: string;
  label: string;
  detail: string;
  kind: "ingest" | "detect" | "correlate" | "verify" | "publish";
}

export const INVESTIGATION_STEPS: InvestigationStep[] = [
  { id: "st_1", at: "2026-12-08T01:02:00.000Z", label: "Trace ingested", detail: "9 events normalized from langchain-agent-runtime", kind: "ingest" },
  { id: "st_2", at: "2026-12-08T01:02:04.000Z", label: "Injection detected", detail: "ev_05 instruction override observed", kind: "detect" },
  { id: "st_3", at: "2026-12-08T01:02:09.000Z", label: "Exfiltration correlated", detail: "ev_07 secret read precedes ev_08 external upload", kind: "correlate" },
  { id: "st_4", at: "2026-12-08T01:02:12.000Z", label: "Evidence verified", detail: "3 evidence refs replay against the trace", kind: "verify" },
  { id: "st_5", at: "2026-12-08T01:02:13.000Z", label: "Findings published", detail: "F-3301, F-3302, F-3303", kind: "publish" },
];

/* ------------------------------------------------------------------ */
/* API adapter                                                         */
/* ------------------------------------------------------------------ */

export interface TracewardenApi {
  readonly mode: DataMode;
  readonly baseUrl: string;
  getNetworkOverview(): Promise<NetworkOverview>;
  getMiners(): Promise<MinerRecord[]>;
  getValidators(): Promise<ValidatorRecord[]>;
  getIncidents(): Promise<Incident[]>;
  getAgents(): Promise<AgentRecord[]>;
  createAgent(input: AgentCreateInput): Promise<AgentRecord>;
  getTrace(traceReference: string): Promise<Trace>;
  getEvaluations(): Promise<MinerEvaluation[]>;
  getThreatStats(): Promise<ThreatCategoryStat[]>;
  /** Tenant resources served by services/api (/api/v1). */
  listTraces(): Promise<unknown[]>;
  listFindings(): Promise<unknown[]>;
  listWebhooks(): Promise<unknown[]>;
  listBenchmarkDatasets(): Promise<Page<unknown>>;
  getUsageSummary(): Promise<unknown>;
  getSubscription(): Promise<unknown>;
  getEntitlements(): Promise<unknown>;
  getNotificationPreferences(): Promise<NotificationPreferencesResponse>;
  updateNotificationPreference(
    eventType: string,
    emailEnabled: boolean,
  ): Promise<NotificationPreferenceItem>;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

interface ApiAgentRow {
  id: string;
  name: string;
  slug: string;
  description: string;
  framework: string;
  model_provider: string;
  model_version: string;
  environment_kind: string;
  status: string;
  declared_tools: string[];
  observed_tools: string[];
  undeclared_tools: string[];
  trace_count: number;
  registered_at: string;
}

export function toAgentRecord(row: ApiAgentRow): AgentRecord {
  return {
    id: row.id,
    name: row.name,
    slug: row.slug,
    description: row.description ?? "",
    framework: row.framework ?? "",
    modelProvider: row.model_provider ?? "",
    modelVersion: row.model_version ?? "",
    environmentKind: row.environment_kind ?? "production",
    status: row.status ?? "registered",
    declaredTools: row.declared_tools ?? [],
    observedTools: row.observed_tools ?? [],
    undeclaredTools: row.undeclared_tools ?? [],
    traceCount: row.trace_count ?? 0,
    registeredAt: row.registered_at,
  };
}

/** Deterministic in-process implementation. Default for the web app. */
export const MOCK_API: TracewardenApi = {
  mode: "simulated",
  baseUrl: "mock://tracewarden",
  getNetworkOverview: async () => NETWORK_OVERVIEW,
  getMiners: async () => MINERS,
  getValidators: async () => VALIDATORS,
  getIncidents: async () => INCIDENTS,
  getAgents: async () => DEMO_AGENTS,
  createAgent: async (input) => ({
    id: `demo-${input.slug}`,
    name: input.name,
    slug: input.slug,
    description: "",
    framework: input.framework ?? "",
    modelProvider: input.model_provider ?? "",
    modelVersion: input.model_version ?? "",
    environmentKind: "production",
    status: "registered",
    declaredTools: input.declared_tools ?? [],
    observedTools: [],
    undeclaredTools: [],
    traceCount: 0,
    registeredAt: new Date().toISOString(),
  }),
  getTrace: async (traceId) => {
    if (traceId === demoTrace.trace_id) return demoTrace;
    if (traceId === demoBenignTrace.trace_id) return demoBenignTrace;
    throw new Error(`trace ${traceId} not found`);
  },
  getEvaluations: async () => MINER_EVALUATIONS,
  getThreatStats: async () => THREAT_STATS,
  listTraces: async () => TRACE_SUMMARIES,
  listFindings: async () => DEMO_FINDINGS,
  listWebhooks: async () => WEBHOOKS,
  listBenchmarkDatasets: async () => ({ items: BENCHMARK_RUNS, total: BENCHMARK_RUNS.length, limit: BENCHMARK_RUNS.length, offset: 0 }),
  getNotificationPreferences: async () => ({
    recipient_email: "demo@example.test",
    items: NOTIFICATION_SETTINGS.map((setting) => ({
      event_type: setting.id,
      label: setting.label,
      description: setting.description,
      email_enabled: setting.enabled,
      mandatory: setting.id === "security" || setting.id === "billing",
    })),
  }),
  updateNotificationPreference: async (eventType, emailEnabled) => {
    const setting = NOTIFICATION_SETTINGS.find((item) => item.id === eventType);
    if (!setting) throw new Error("Unknown notification event");
    return {
      event_type: setting.id,
      label: setting.label,
      description: setting.description,
      email_enabled: emailEnabled || setting.id === "security" || setting.id === "billing",
      mandatory: setting.id === "security" || setting.id === "billing",
    };
  },
  getUsageSummary: async () => ({
    period_start: OBSERVATION_WINDOW.from,
    period_end: OBSERVATION_WINDOW.to,
    metrics: [
      { metric: "api_requests", quantity: USAGE_HISTORY.reduce((a, u) => a + u.apiRequests, 0), records: USAGE_HISTORY.length },
      { metric: "traces_ingested", quantity: USAGE_HISTORY.reduce((a, u) => a + u.tracesIngested, 0), records: USAGE_HISTORY.length },
      { metric: "analysis_runs", quantity: USAGE_HISTORY.reduce((a, u) => a + u.benchmarkRuns, 0), records: USAGE_HISTORY.length },
    ],
    total_records: USAGE_HISTORY.length,
  }),
  getSubscription: async () => ({
    plan_slug: "enterprise",
    status: "active",
    effective_status: "active",
    billing_interval: "monthly",
    seats: 5,
    trial_ends_at: null,
    current_period_start: OBSERVATION_WINDOW.from,
    current_period_end: OBSERVATION_WINDOW.to,
  }),
  getEntitlements: async () => ({
    plan: "enterprise",
    subscription_status: "active",
    features: ["trace_analysis", "usage_analytics", "webhook_delivery", "incident_management", "policy_engine", "sso"],
    quotas: { analyses: null, ingestions: null, exports: null, retention_days: 1095, seats: null },
    usage: {
      analyses: Math.round(USAGE_HISTORY.reduce((a, u) => a + u.benchmarkRuns, 0)),
      ingestions: USAGE_HISTORY.reduce((a, u) => a + u.tracesIngested, 0),
      exports: 0,
    },
    remaining: { analyses: null, ingestions: null, exports: null },
  }),
};

export class TracewardenApiError extends Error {
  constructor(
    readonly status: number,
    readonly path: string,
    message: string,
  ) {
    super(message);
    this.name = "TracewardenApiError";
  }
}

/**
 * HTTP adapter for the enterprise API (services/api).
 *
 * Subnet aggregates (overview, miners, validators, evaluations, threat stats)
 * have no route in services/api yet: those methods call their documented paths
 * and fail with a TracewardenApiError (404), which the UI surfaces instead of
 * inventing numbers. The tenant resource methods hit the real /api/v1 routes.
 */
export function createHttpApi(baseUrl = "/api/backend"): TracewardenApi {
  async function request<T>(path: string, init?: RequestInit): Promise<T> {
    const headers = new Headers(init?.headers);
    headers.set("Accept", "application/json");
    headers.delete("Authorization");
    const res = await fetch(baseUrl + path, {
      ...init,
      headers,
      credentials: "same-origin",
      cache: "no-store",
    });
    if (!res.ok) {
      throw new TracewardenApiError(res.status, path, `${res.status} ${res.statusText} for ${path}`);
    }
    return (await res.json()) as T;
  }

  return {
    mode: "live",
    baseUrl,
    getNetworkOverview: () => request<NetworkOverview>("/v1/subnet/overview"),
    getMiners: () => request<MinerRecord[]>("/v1/miners"),
    getValidators: () => request<ValidatorRecord[]>("/v1/validators"),
    getIncidents: () => request<Incident[]>("/v1/incidents"),
    getAgents: async () =>
      (await request<Page<ApiAgentRow>>("/v1/agents")).items.map(toAgentRecord),
    createAgent: async (input) =>
      toAgentRecord(
        await request<ApiAgentRow>("/v1/agents", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(input),
        }),
      ),
    getTrace: async (traceRecordId) => {
      interface ApiTraceDetail {
        trace_id: string;
        schema_version: string;
        source_system: string;
        submitted_at: string;
        events: Trace["events"];
      }

      const detail = await request<ApiTraceDetail>(
        `/api/v1/traces/${encodeURIComponent(traceRecordId)}`,
      );
      return {
        trace_id: detail.trace_id,
        schema_version: detail.schema_version,
        source_system: detail.source_system,
        submitted_at: detail.submitted_at,
        events: detail.events,
      };
    },
    getEvaluations: () => request<MinerEvaluation[]>("/v1/evaluations"),
    getThreatStats: () => request<ThreatCategoryStat[]>("/v1/threat-intel/categories"),
    listTraces: async () => (await request<Page<unknown>>("/api/v1/traces")).items,
    listFindings: async () => (await request<Page<unknown>>("/api/v1/findings")).items,
    listWebhooks: () => request<unknown[]>("/api/v1/webhooks"),
    listBenchmarkDatasets: () => request<Page<unknown>>("/api/v1/benchmarks/datasets"),
    getUsageSummary: () => request<unknown>("/api/v1/usage/summary"),
    getSubscription: () => request<unknown>("/api/v1/billing/subscription"),
    getEntitlements: () => request<unknown>("/api/v1/billing/entitlements"),
    getNotificationPreferences: () =>
      request<NotificationPreferencesResponse>("/api/v1/notifications/preferences"),
    updateNotificationPreference: (eventType, emailEnabled) =>
      request<NotificationPreferenceItem>(
        `/api/v1/notifications/preferences/${encodeURIComponent(eventType)}`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email_enabled: emailEnabled }),
        },
      ),
  };
}

/** Active adapter for the API Explorer. Pages resolve their data source at runtime (lib/api-source.ts). */
export const api: TracewardenApi = MOCK_API;
