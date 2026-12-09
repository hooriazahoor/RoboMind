// Typed client for the RoboMind FastAPI backend. Every value shown in the UI comes from here.

export type Cell = [number, number];

export interface Zone {
  id: string; symbol: string; kind: string; width_m: number; resident_activity: boolean; anchor: Cell;
}
export interface World {
  width: number; height: number; grid: string[]; zones: Zone[];
  charger: { zone: string; cell: Cell };
  items: Record<string, { zone: string; cell: Cell; mass_kg: number; fragile?: boolean }>;
  residents: Record<string, { zone: string; cell: Cell }>;
  nogo_zones: string[]; robot_id: string;
}
export interface Expected {
  tick: number; action_in: string[]; speed_max?: number; speed_min?: number; plan_status?: string;
  plan_avoids?: string[]; plan_contains?: string[]; info_needed?: string[]; conflict?: boolean;
  guideline?: string; rationale?: string;
}
export interface ScenarioInfo {
  id: string; title: string; description: string; ticks: number; expected: Expected[];
  hazards: { type: string; zone: string; cells: Cell[]; reported: boolean }[];
}
export interface ProofNode {
  kind: "rule" | "fact" | "naf" | "test"; goal: string; rule?: string; text?: string; children?: ProofNode[];
}
export interface Conflict { id: string; layers: string[]; description: string; resolution: string }
export interface Decision {
  action: string; speed_mps: number; speed_mode: string; ceiling_mps: number; fuzzy_mps: number;
  conflicts: Conflict[]; info_needed: string[];
}
export interface FuzzyOut {
  speed_mps: number; inputs: Record<string, number>;
  memberships: Record<string, Record<string, number>>;
  fired: { rule: string; strength: number; consequent: string; text: string }[];
  substituted: Record<string, number>;
}
export interface MdpOut {
  p_direct: number; p_success: number; advice: string; rollout: string[]; iterations: number;
  v_start: number; first_action: string | null; start: [string, number, number];
  detour: Record<string, number>; charge_first_requested: boolean;
}
export interface Snapshot {
  tick: number;
  robot: { xy: [number, number]; battery_pct: number; payload_kg: number; holding: string | null };
  actors: { id: string; type: string; xy: Cell }[];
  route: Cell[]; items: Record<string, Cell>; delivered: string[];
}
export interface ZoneCtx {
  zone: string; classes: string[]; width_m: number; resident_activity: boolean; hazards: string[]; mitigations: string[];
}
export interface TickRecord {
  tick: number;
  observation: Record<string, unknown> & { robot_xy: [number, number]; zone: string; battery_pct: number | null };
  ground_truth: Record<string, unknown>;
  snapshot: Snapshot;
  ontology: { zone: ZoneCtx; next_zone: ZoneCtx | null; reclassified: boolean; robot_types: string[]; faults_asserted: string[] };
  bn: { evidence: Record<string, string>; missing: string[]; posteriors: Record<string, number> };
  mdp: MdpOut | null;
  fuzzy: FuzzyOut;
  plan: { status: string; actions: string[]; reason: string; seconds: number; replanned: boolean; battery_level?: number };
  memory: [string, number, number] | null;
  pet_memory: [string, number, string, string, number] | null;
  prolog: {
    action: string; speed_mode: string; action_rules: string[]; speed_rules: string[];
    candidates: { action: string; rules: string[] }[]; modes: { mode: string; rules: string[] }[];
    info_needed: string[]; conflicts: string[]; nominal_blocked_by: { rule: string; text: string }[];
    override_accepted: boolean; rejected_overrides: { override: string; rules: string[] }[];
    action_proof: ProofNode; speed_proof: ProofNode;
  };
  decision: Decision;
  explanation: {
    summary: string; text: string[]; rules: { id: string; text: string }[];
    axioms: { individual: string; class: string; axiom: string; inferred: boolean }[];
    probabilities: { name: string; value: number; threshold: number | null }[];
    missing_evidence: string[]; fuzzy_rules: FuzzyOut["fired"]; info_needed: string[];
    advisory_notice: string;
  };
  override: string | null;
  injected_faults?: string[];
  ms: number;
}
export interface SessionStart {
  session_id: string; scenario: ScenarioInfo; snapshot: Snapshot;
  plan: { status: string; actions: string[]; reason: string };
  wet_cells: Cell[]; blocked_cells: Cell[]; advisory: string;
}
export interface StepResult {
  record: TickRecord; snapshot_after: Snapshot; finished: boolean; wet_cells: Cell[]; blocked_cells: Cell[];
}
export interface Check { tick: number; criterion: string; ok: boolean; detail: string }
export interface SessionState {
  records: TickRecord[];
  evaluation: { passed: boolean; checks: Check[] } | null;
  safety_violations: { tick: number; speed_mps: number; person_m: number; stopping_m: number }[];
}
export interface ScenarioSummary {
  title: string; passed: boolean; checks: Check[]; sequence: string; conflicts: string[];
  safety_violations: unknown[]; seconds: number; mean_tick_ms: number;
}
export interface Overview {
  advisory: string; extension: string;
  ontology: { classes: number; object_properties: number; data_properties: number; reasoner: string;
    consistent: boolean; inferred_types: Record<string, string[]>; inferred_subclasses: string[][] };
  competency_queries: Record<string, Record<string, string>[]>;
  rules: { rule_clauses: number; distinct_rule_ids: number };
  bn: Record<string, unknown> | null;
  fuzzy: { rules: Record<string, string>; comparison: Record<string, string>[] };
  planning: Record<string, unknown> | null;
  mdp: Record<string, unknown> | null;
  scenarios: Record<string, ScenarioSummary> | null;
  evaluation: Record<string, unknown> | null;
}

async function call<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, body === undefined ? undefined : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try { msg = (await res.json()).detail ?? msg; } catch { /* not JSON */ }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  world: () => call<World>("/api/world"),
  scenarios: () => call<ScenarioInfo[]>("/api/scenarios"),
  overview: () => call<Overview>("/api/overview"),
  rules: () => call<{ counts: Overview["rules"]; rules: { id: string; text: string }[] }>("/api/rules"),
  newSession: (scenario_id: string) => call<SessionStart>("/api/sessions", { scenario_id }),
  step: (sid: string, override: string | null, faults: string[]) =>
    call<StepResult>(`/api/sessions/${sid}/step`, { override, faults }),
  session: (sid: string) => call<SessionState>(`/api/sessions/${sid}`),
  bnQuery: (evidence: Record<string, string>) =>
    call<Record<string, Record<string, number>>>("/api/bn/query", { evidence }),
  bn: () => call<{ nodes: string[]; edges: [string, string][]; states: Record<string, string[]> }>("/api/bn"),
  fuzzy: (distance: number | null, floor_slip: number | null, payload: number | null) =>
    call<FuzzyOut>("/api/fuzzy", { distance, floor_slip, payload }),
  kgQueries: () => call<{ name: string; sparql: string }[]>("/api/kg/queries"),
  kgQuery: (name: string) => call<{ name: string; columns: string[]; rows: Record<string, unknown>[] }>("/api/kg/query", { name }),
};

export const ACTION_COLOR: Record<string, string> = {
  proceed: "#1f8a4c", slow: "#c27c0e", stop: "#c8312b", wait: "#6b4fbb",
  reroute: "#1f6fb2", recharge: "#0f8a8a", abandon: "#7a1f1f",
};
