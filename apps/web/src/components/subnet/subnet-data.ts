/**
 * Live subnet records shared by the explorer's 3D graph, static fallback and
 * detail panel. The shapes mirror the chain-read API:
 *   GET /api/v1/subnet/overview, /nodes, /weights
 * Nothing here is fixture data; every field comes from the API response.
 */

export type NeuronRole = "validator" | "miner";

/** One neuron as returned by GET /api/v1/subnet/nodes. */
export interface NeuronRow {
  uid: number;
  hotkey: string;
  coldkey: string;
  role: NeuronRole;
  stake: number;
  incentive: number;
  emission: number;
  rank: number;
  trust: number;
  consensus: number;
  validator_permit: boolean;
  active: boolean;
}

export interface NeuronPage {
  items: NeuronRow[];
  total: number;
  limit: number;
  offset: number;
}

export interface SubnetOverview {
  netuid: number;
  network: string;
  block: number;
  captured_at: string;
  validator_count: number;
  miner_count: number;
  active_miner_count: number;
  total_stake: number;
  total_emission: number;
}

export interface WeightEntry {
  target_uid: number;
  target_hotkey: string | null;
  weight: number;
}

export interface WeightRow {
  validator_uid: number;
  validator_hotkey: string | null;
  weights: WeightEntry[];
}

export interface WeightsResponse {
  netuid: number;
  block: number;
  captured_at: string;
  rows: WeightRow[];
}

/** The view model used by the graph, fallback and detail panel. */
export interface SubnetNeuron {
  id: string;
  uid: number;
  hotkey: string;
  coldkey: string;
  role: NeuronRole;
  stake: number;
  incentive: number;
  emission: number;
  rank: number;
  trust: number;
  consensus: number;
  validatorPermit: boolean;
  active: boolean;
}

export interface SubnetEdge {
  from: string;
  to: string;
  weight: number;
}

/** Stable view id: the chain UID is unique within a subnet. */
export function neuronId(uid: number): string {
  return `neuron-${uid}`;
}

export function toSubnetNeuron(row: NeuronRow): SubnetNeuron {
  return {
    id: neuronId(row.uid),
    uid: row.uid,
    hotkey: row.hotkey,
    coldkey: row.coldkey,
    role: row.role,
    stake: row.stake,
    incentive: row.incentive,
    emission: row.emission,
    rank: row.rank,
    trust: row.trust,
    consensus: row.consensus,
    validatorPermit: row.validator_permit,
    active: row.active,
  };
}

/**
 * Real validator→target edges from the on-chain weight matrix. Only entries
 * whose target is a neuron in the current snapshot are kept.
 */
export function buildWeightEdges(neurons: SubnetNeuron[], weights: WeightsResponse | undefined): SubnetEdge[] {
  if (!weights) return [];
  const idByUid = new Map(neurons.map((n) => [n.uid, n.id]));
  const edges: SubnetEdge[] = [];
  for (const row of weights.rows) {
    const from = idByUid.get(row.validator_uid);
    if (from === undefined) continue;
    for (const entry of row.weights) {
      const to = idByUid.get(entry.target_uid);
      if (to !== undefined && entry.weight > 0) edges.push({ from, to, weight: entry.weight });
    }
  }
  return edges;
}
