import { useEffect, useState } from "react";
import type { FuzzyOut, Overview, TickRecord } from "../api";
import { api } from "../api";
import { ActionBadge, ProofTree } from "./Decision";

function Bar({ value, threshold, label }: { value: number; threshold?: number | null; label: string }) {
  const over = threshold != null && value >= threshold;
  return (
    <div className="bar-row">
      <span className="bar-label">{label}</span>
      <div className="bar" role="meter" aria-valuemin={0} aria-valuemax={1} aria-valuenow={value} aria-label={label}>
        <div className={`bar-fill${over ? " over" : ""}`} style={{ width: `${Math.min(100, value * 100)}%` }} />
        {threshold != null && <div className="bar-threshold" style={{ left: `${threshold * 100}%` }} title={`threshold ${threshold}`} />}
      </div>
      <span className="bar-value">{value.toFixed(3)}</span>
    </div>
  );
}

// ------------------------------------------------------------------ ontology + KG context
export function OntologyPanel({ rec }: { rec: TickRecord }) {
  const ctxs = [rec.ontology.zone, rec.ontology.next_zone].filter(Boolean);
  const inferred = new Set(rec.explanation.axioms.filter((a) => a.inferred).map((a) => `${a.individual}:${a.class}`));
  return (
    <div className="layer-grid">
      {ctxs.map((z, i) => z && (
        <div key={i} className="card">
          <h4>{i === 0 ? "Current zone" : "Next zone"}: {z.zone}</h4>
          <p className="muted">width {z.width_m} m · {z.resident_activity ? "residents usually spend time here" : "transit zone"}</p>
          <div className="chips">
            {z.classes.map((c) => (
              <span key={c} className={`chip${inferred.has(`${z.zone}:${c}`) ? " inferred" : ""}`}
                title={inferred.has(`${z.zone}:${c}`) ? "inferred by HermiT" : "asserted"}>{c}</span>
            ))}
          </div>
          {z.hazards.length > 0 && <p>Hazards: <b>{z.hazards.join(", ")}</b></p>}
          {z.mitigations.length > 0 && <p>Mitigations (KG): {z.mitigations.join(", ")}</p>}
        </div>
      ))}
      <div className="card">
        <h4>Robot (ontology classification)</h4>
        <div className="chips">{rec.ontology.robot_types.map((c) => <span key={c} className="chip">{c}</span>)}</div>
        <p>Faults asserted: {rec.ontology.faults_asserted.length ? rec.ontology.faults_asserted.join(", ") : "none"}</p>
        <p className="muted">{rec.ontology.reclassified ? "HermiT re-ran this tick (battery or fault change)." : "Reasoner result reused (cached situation)."}</p>
      </div>
      <div className="card wide">
        <h4>Axioms used in this decision</h4>
        <table className="tbl">
          <thead><tr><th>individual</th><th>class</th><th>axiom</th><th>source</th></tr></thead>
          <tbody>{rec.explanation.axioms.map((a, i) => (
            <tr key={i}><td>{a.individual}</td><td>{a.class}</td><td><code>{a.axiom}</code></td><td>{a.inferred ? "HermiT-inferred" : "asserted"}</td></tr>
          ))}</tbody>
        </table>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ Bayesian network (+ what-if)
const BN_EVIDENCE: Record<string, string[]> = {
  ZoneActivity: ["activity", "transit"], CameraPerson: ["yes", "no"], LidarObstacle: ["yes", "no"],
  PetTag: ["yes", "no"], WetReport: ["yes", "no"], WheelSlip: ["yes", "no"],
};

export function BNPanel({ rec }: { rec: TickRecord }) {
  const th: Record<string, number | null> = Object.fromEntries(rec.explanation.probabilities.map((p) => [p.name, p.threshold]));
  const [ev, setEv] = useState<Record<string, string>>({});
  const [post, setPost] = useState<Record<string, Record<string, number>> | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { setEv(rec.bn.evidence); }, [rec]);
  useEffect(() => {
    api.bnQuery(ev).then((p) => { setPost(p); setErr(null); }).catch((e) => setErr(String(e)));
  }, [ev]);
  return (
    <div className="layer-grid">
      <div className="card">
        <h4>Posteriors used this tick (variable elimination)</h4>
        {Object.entries(rec.bn.posteriors).map(([k, v]) => <Bar key={k} label={k} value={v} threshold={th[k]} />)}
        <p className="muted">Evidence: {Object.entries(rec.bn.evidence).map(([k, v]) => `${k}=${v}`).join(", ")}</p>
        {rec.bn.missing.length > 0 && <p className="info-needed">Missing (summed out, not assumed "no"): {rec.bn.missing.join(", ")}</p>}
      </div>
      <div className="card">
        <h4>What-if: change the evidence</h4>
        <div className="ev-grid">
          {Object.entries(BN_EVIDENCE).map(([node, states]) => (
            <label key={node}>{node}
              <select value={ev[node] ?? ""} onChange={(e) => {
                const n = { ...ev }; if (e.target.value) n[node] = e.target.value; else delete n[node]; setEv(n);
              }}>
                <option value="">unknown</option>
                {states.map((s) => <option key={s}>{s}</option>)}
              </select>
            </label>
          ))}
        </div>
        {err && <p className="error">{err}</p>}
        {post && ["PersonInPath", "LidarFault", "FloorWet", "PetNear"].filter((n) => post[n]).map((n) =>
          <Bar key={n} label={`P(${n}=yes)`} value={post[n].yes} />)}
        {post?.CollisionRisk && <Bar label="P(CollisionRisk=high)" value={post.CollisionRisk.high} />}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ MDP extension
export function MDPPanel({ rec, history }: { rec: TickRecord; history: TickRecord[] }) {
  if (!rec.mdp) return <p className="muted">The MDP extension is switched off (config extension.selected or the mdp ablation).</p>;
  const m = rec.mdp;
  const threshold = rec.explanation.probabilities.find((p) => p.name === "mission_success (MDP)")?.threshold ?? 0.9;
  const pts = history.filter((r) => r.mdp);
  const W = 420, H = 120, n = Math.max(pts.length - 1, 1);
  const line = (f: (r: TickRecord) => number) => pts.map((r, i) => `${(i / n) * W},${H - f(r) * H}`).join(" ");
  return (
    <div className="layer-grid">
      <div className="card">
        <h4>Go now or charge first? (value iteration)</h4>
        <p className="muted">State: zone <b>{m.start[0]}</b>, battery level <b>b{m.start[1]}</b>, mission stage <b>{m.start[2]}</b> · {m.iterations} sweeps · V* = {m.v_start.toFixed(1)}</p>
        <Bar label="P(complete without charging)" value={m.p_direct} threshold={threshold} />
        <Bar label="P(optimal policy completes)" value={m.p_success} />
        <p>Optimal policy advice: <b>{m.advice}</b> · first action <code>{m.first_action ?? "-"}</code></p>
        <p className={m.charge_first_requested ? "info-needed" : "muted"}>{m.charge_first_requested
          ? "Charge-first re-plan requested: rules r59 + r61 recommend recharging before the mission."
          : "No charge-first re-plan: the risk is within the tolerance (or π* does not charge first)."}</p>
        <h4>Most likely rollout of π*</h4>
        <ol className="plan">{m.rollout.map((a, i) => <li key={i}><code>{a}</code></li>)}</ol>
      </div>
      <div className="card">
        <h4>P(complete without charging) over the ticks so far</h4>
        <svg viewBox={`-4 -4 ${W + 8} ${H + 8}`} className="spark" role="img" aria-label="MDP mission-success probability over time">
          <line x1={0} x2={W} y1={H - threshold * H} y2={H - threshold * H} stroke="#c8312b" strokeDasharray="3 3" />
          <polyline points={line((r) => r.mdp!.p_direct)} fill="none" stroke="#1f6fb2" strokeWidth={2.5} />
        </svg>
        <p className="muted"><span style={{ color: "#1f6fb2" }}>■</span> P_direct <span style={{ color: "#c8312b" }}>- -</span> threshold {threshold}</p>
        <h4>Detour probabilities (from the ontology classes in the KG)</h4>
        <table className="tbl"><thead><tr><th>zone</th><th>P(detour)</th></tr></thead>
          <tbody>{Object.entries(m.detour).map(([z, p]) => <tr key={z}><td>{z}</td><td>{p.toFixed(2)}</td></tr>)}</tbody></table>
        <img className="figure" src="/api/figures/mdp/battery_sweep.png" alt="Probability of completing the S05 mission against starting battery: deterministic plan versus MDP policy" />
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ fuzzy (+ what-if)
export function FuzzyPanel({ rec }: { rec: TickRecord }) {
  const f = rec.fuzzy;
  const [q, setQ] = useState({ distance: 2, floor_slip: 0.1, payload: 1 });
  const [out, setOut] = useState<FuzzyOut | null>(null);
  useEffect(() => { api.fuzzy(q.distance, q.floor_slip, q.payload).then(setOut).catch(() => setOut(null)); }, [q]);
  return (
    <div className="layer-grid">
      <div className="card">
        <h4>This tick: {f.speed_mps.toFixed(2)} m/s (Mamdani, centroid)</h4>
        <p className="muted">Inputs: {Object.entries(f.inputs).map(([k, v]) => `${k}=${v}`).join(", ")}</p>
        {Object.keys(f.substituted).length > 0 && <p className="info-needed">Missing input replaced by a conservative value: {Object.entries(f.substituted).map(([k, v]) => `${k}=${v}`).join(", ")}</p>}
        {f.fired.map((r) => <div key={r.rule}><Bar label={`${r.rule} → ${r.consequent}`} value={r.strength} /><div className="muted small">{r.text}</div></div>)}
        <p className="muted">The arbiter applies min(fuzzy, rule ceiling): {f.speed_mps.toFixed(2)} vs {rec.decision.ceiling_mps.toFixed(2)} → {rec.decision.speed_mps.toFixed(2)} m/s.</p>
      </div>
      <div className="card">
        <h4>What-if: fuzzy controller</h4>
        <label className="slider">obstacle distance {q.distance.toFixed(1)} m
          <input type="range" min={0} max={8} step={0.1} value={q.distance} onChange={(e) => setQ({ ...q, distance: +e.target.value })} /></label>
        <label className="slider">P(floor wet) {q.floor_slip.toFixed(2)}
          <input type="range" min={0} max={1} step={0.01} value={q.floor_slip} onChange={(e) => setQ({ ...q, floor_slip: +e.target.value })} /></label>
        <label className="slider">payload {q.payload} kg
          <input type="range" min={0} max={10} step={0.1} value={q.payload} onChange={(e) => setQ({ ...q, payload: +e.target.value })} /></label>
        {out && <>
          <p className="big-number">{out.speed_mps.toFixed(2)} m/s</p>
          {out.fired.slice(0, 4).map((r) => <Bar key={r.rule} label={`${r.rule} → ${r.consequent}`} value={r.strength} />)}
        </>}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ planning
export function PlanPanel({ rec }: { rec: TickRecord }) {
  const p = rec.plan;
  return (
    <div className="card">
      <h4>PDDL plan: <span className={`plan-status ${p.status}`}>{p.status}</span>{p.replanned && <span className="chip inferred">re-planned this tick</span>}</h4>
      {p.reason && <p>{p.reason}</p>}
      <p className="muted">pyperplan A* + LM-cut · {p.seconds?.toFixed(2)} s · battery level {p.battery_level ?? "-"}</p>
      <ol className="plan">{p.actions.map((a, i) => <li key={i}><code>{a}</code></li>)}</ol>
      {p.actions.length === 0 && <p className="muted">No actions (mission done or no plan exists).</p>}
    </div>
  );
}

// ------------------------------------------------------------------ rules
export function RulesPanel({ rec }: { rec: TickRecord }) {
  const pr = rec.prolog;
  return (
    <div className="layer-grid">
      <div className="card">
        <h4>Why <ActionBadge action={pr.action} small />? (proof tree)</h4>
        <ul className="proof-root"><ProofTree node={pr.action_proof} /></ul>
      </div>
      <div className="card">
        <h4>Why speed mode “{pr.speed_mode}”?</h4>
        <ul className="proof-root"><ProofTree node={pr.speed_proof} /></ul>
        {pr.nominal_blocked_by.length > 0 && <>
          <h4>Why not nominal speed?</h4>
          <ul>{pr.nominal_blocked_by.map((b) => <li key={b.rule}><b className="rid">{b.rule}</b> {b.text}</li>)}</ul>
        </>}
      </div>
      <div className="card">
        <h4>All derivable actions (highest priority wins)</h4>
        <ul>{pr.candidates.map((c) => <li key={c.action}><ActionBadge action={c.action} small /> via {c.rules.join(" ← ")}</li>)}</ul>
        <h4>All derivable speed modes (most restrictive wins)</h4>
        <ul>{pr.modes.map((m) => <li key={m.mode}><b>{m.mode}</b> via {m.rules.join(" ← ")}</li>)}</ul>
        {pr.rejected_overrides.length > 0 && <p className="override vetoed">Rejected override: {pr.rejected_overrides.map((o) => `${o.override} (${o.rules.join(", ")})`).join("; ")}</p>}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ knowledge graph
export function KGPanel() {
  const [qs, setQs] = useState<{ name: string; sparql: string }[]>([]);
  const [sel, setSel] = useState<string>("");
  const [res, setRes] = useState<{ columns: string[]; rows: Record<string, unknown>[] } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api.kgQueries().then((q) => { setQs(q); setSel(q[0]?.name ?? ""); }); }, []);
  useEffect(() => {
    if (!sel) return;
    setRes(null);
    api.kgQuery(sel).then((r) => { setRes(r); setErr(null); }).catch((e) => setErr(String(e)));
  }, [sel]);
  const q = qs.find((x) => x.name === sel);
  return (
    <div className="layer-grid">
      <div className="card">
        <h4>Competency questions (SPARQL over the KG snapshot)</h4>
        <select value={sel} onChange={(e) => setSel(e.target.value)} aria-label="Competency question">
          {qs.map((x) => <option key={x.name}>{x.name}</option>)}
        </select>
        {q && <pre className="sparql">{q.sparql}</pre>}
      </div>
      <div className="card">
        <h4>Result {res && `(${res.rows.length} rows)`}</h4>
        {err && <p className="error">{err}</p>}
        {res && <table className="tbl"><thead><tr>{res.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
          <tbody>{res.rows.map((r, i) => <tr key={i}>{res.columns.map((c) => <td key={c}>{String(r[c] ?? "")}</td>)}</tr>)}</tbody></table>}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ evaluation
export function EvaluationPanel({ overview }: { overview: Overview | null }) {
  const sc = overview?.scenarios;
  if (!sc) return <p className="muted">Run <code>python scripts/run_scenarios.py</code> to produce the scenario results.</p>;
  const passed = Object.values(sc).filter((s) => s.passed).length;
  return (
    <div className="card">
      <h4>All 10 scenarios against the expert labels: {passed}/{Object.keys(sc).length} pass</h4>
      <p className="muted">From results/scenarios/summary.json (scripts/run_scenarios.py). Labels are expert-drafted and pending team review.</p>
      <table className="tbl">
        <thead><tr><th>ID</th><th>scenario</th><th>result</th><th>criteria</th><th>unsafe ticks</th><th>conflicts</th></tr></thead>
        <tbody>{Object.entries(sc).map(([id, s]) => (
          <tr key={id}>
            <td>{id}</td><td>{s.title}</td>
            <td className={s.passed ? "pass" : "fail"}>{s.passed ? "PASS" : "FAIL"}</td>
            <td>{s.checks.map((c) => `${c.criterion} ${c.ok ? "✓" : "✗"}`).join(" · ")}</td>
            <td>{s.safety_violations.length}</td>
            <td>{s.conflicts.join(", ") || "-"}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}
