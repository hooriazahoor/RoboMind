import { useCallback, useEffect, useState } from "react";
import type { Cell, Overview, ScenarioInfo, SessionState, Snapshot, TickRecord, World } from "./api";
import { ACTION_COLOR, api } from "./api";
import { DecisionPanel } from "./components/Decision";
import { BNPanel, EvaluationPanel, FuzzyPanel, KGPanel, MDPPanel, OntologyPanel, PlanPanel, RulesPanel } from "./components/Layers";
import { HomeMap, MapLegend } from "./components/HomeMap";

const OVERRIDES = ["", "proceed", "slow", "stop", "wait", "reroute", "recharge", "abandon"];
const SENSORS = ["lidar", "camera", "pet_tag", "battery", "odometry"];
const TABS = ["Rules & proof", "Ontology", "Bayesian net", "MDP", "Fuzzy", "Plan", "Knowledge graph", "Evaluation"] as const;
type Tab = (typeof TABS)[number];

export default function App() {
  const [world, setWorld] = useState<World | null>(null);
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([]);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [scenarioId, setScenarioId] = useState("S01");
  const [sid, setSid] = useState<string | null>(null);
  const [records, setRecords] = useState<TickRecord[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [wet, setWet] = useState<Cell[]>([]);
  const [blocked, setBlocked] = useState<Cell[]>([]);
  const [finished, setFinished] = useState(false);
  const [override, setOverride] = useState("");
  const [faults, setFaults] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("Rules & proof");
  const [check, setCheck] = useState<SessionState | null>(null);

  useEffect(() => {
    Promise.all([api.world(), api.scenarios(), api.overview()])
      .then(([w, s, o]) => { setWorld(w); setScenarios(s); setOverview(o); })
      .catch((e) => setError(`Backend not reachable (${e.message}). Start it with: uvicorn robomind.api.app:app --port 8000`));
  }, []);

  const start = useCallback(async (id: string) => {
    setBusy(true); setError(null);
    try {
      const s = await api.newSession(id);
      setSid(s.session_id); setRecords([]); setSelected(null); setSnapshot(s.snapshot);
      setWet(s.wet_cells); setBlocked(s.blocked_cells); setFinished(false); setCheck(null);
    } catch (e) { setError(String(e)); } finally { setBusy(false); }
  }, []);

  useEffect(() => { if (world) start(scenarioId); }, [world, scenarioId, start]);

  const step = useCallback(async (n = 1) => {
    if (!sid) return;
    setBusy(true); setError(null);
    try {
      let done = finished;
      for (let i = 0; i < n && !done; i++) {
        const r = await api.step(sid, i === 0 && override ? override : null, i === 0 ? faults : []);
        setRecords((prev) => [...prev, r.record]);
        setSelected(null);
        setSnapshot(r.snapshot_after); setWet(r.wet_cells); setBlocked(r.blocked_cells);
        done = r.finished;
      }
      setFinished(done); setOverride(""); setFaults([]);
      setCheck(await api.session(sid));
    } catch (e) { setError(String(e)); } finally { setBusy(false); }
  }, [sid, finished, override, faults]);

  const scenario = scenarios.find((s) => s.id === scenarioId);
  const rec = selected !== null ? records[selected] : records[records.length - 1];
  const mapSnap = selected !== null ? records[selected]?.snapshot : rec?.snapshot ?? snapshot;
  const history = selected !== null ? records.slice(0, selected + 1) : records;

  return (
    <div className="app">
      <div className="advisory-banner" role="note">
        <strong>ADVISORY ONLY</strong> — RoboMind recommends; a human supervisor decides. Simulation only: no connection to any real robot.
        It is not a safety function and does not replace an emergency stop, certified safety-rated hardware, or a formal safety assessment.
      </div>
      <header className="topbar">
        <div className="brand"><span className="logo">RM</span><div><h1>RoboMind</h1><p>Hybrid knowledge-based decision support · domestic service robot</p></div></div>
        {overview && (
          <ul className="stats" aria-label="System size">
            <li><b>{overview.ontology.classes}</b> OWL classes</li>
            <li><b>{Object.values(overview.ontology.inferred_types).reduce((a, b) => a + b.length, 0)}</b> inferred types</li>
            <li><b>{Object.keys(overview.competency_queries).length}</b> SPARQL CQs</li>
            <li><b>{overview.rules.distinct_rule_ids}</b> Prolog rules</li>
            <li><b>11</b> BN nodes</li>
            <li><b>{Object.keys(overview.fuzzy.rules).length}</b> fuzzy rules</li>
            <li>extension <b>{overview.extension.toUpperCase()}</b></li>
          </ul>
        )}
      </header>

      {error && <div className="error-banner" role="alert">{error}</div>}

      <main className="layout">
        <aside className="panel controls">
          <label className="field">Scenario
            <select value={scenarioId} onChange={(e) => setScenarioId(e.target.value)} disabled={busy}>
              {scenarios.map((s) => <option key={s.id} value={s.id}>{s.id} — {s.title}</option>)}
            </select>
          </label>
          {scenario && <p className="scenario-desc">{scenario.description}</p>}
          <div className="btn-row">
            <button onClick={() => step(1)} disabled={busy || finished || !sid}>Step ▸</button>
            <button onClick={() => step(scenario?.ticks ?? 10)} disabled={busy || finished || !sid}>Run to end ▸▸</button>
            <button className="ghost" onClick={() => start(scenarioId)} disabled={busy}>Reset</button>
          </div>
          <fieldset>
            <legend>Supervisor override (next tick)</legend>
            <select value={override} onChange={(e) => setOverride(e.target.value)} aria-label="Supervisor override">
              {OVERRIDES.map((o) => <option key={o} value={o}>{o || "none"}</option>)}
            </select>
            <p className="hint">Hard safety rules (r48, r49, r57, r58) can veto it.</p>
          </fieldset>
          <fieldset>
            <legend>What-if: sensor dropout from next tick</legend>
            {SENSORS.map((s) => (
              <label key={s} className="check">
                <input type="checkbox" checked={faults.includes(s)}
                  onChange={(e) => setFaults(e.target.checked ? [...faults, s] : faults.filter((x) => x !== s))} /> {s}
              </label>
            ))}
          </fieldset>
          <div className="timeline" aria-label="Decisions per tick">
            <h4>Ticks {busy && <span className="spinner" aria-label="working" />}</h4>
            <div className="chips">
              {records.map((r, i) => (
                <button key={i} className={`tick${(selected ?? records.length - 1) === i ? " sel" : ""}`}
                  style={{ borderColor: ACTION_COLOR[r.decision.action], color: ACTION_COLOR[r.decision.action] }}
                  onClick={() => setSelected(i === records.length - 1 ? null : i)} title={r.explanation.summary}>
                  t{r.tick} {r.decision.action}
                </button>
              ))}
              {records.length === 0 && <span className="muted">Press Step to run the first tick.</span>}
            </div>
          </div>
          {scenario && (
            <div className="expected">
              <h4>Expert label</h4>
              {scenario.expected.map((e, i) => (
                <p key={i}>t{e.tick}: {e.action_in.join(" / ")}{e.speed_max !== undefined && `, ≤ ${e.speed_max} m/s`}{e.speed_min !== undefined && `, ≥ ${e.speed_min} m/s`}
                  {e.rationale && <span className="muted"> — {e.rationale}</span>}</p>
              ))}
              {check?.evaluation && (
                <p className={check.evaluation.passed ? "pass" : "fail"}>
                  {check.evaluation.passed ? "✓ matches the label" : "✗ differs: " + check.evaluation.checks.filter((c) => !c.ok).map((c) => c.detail).join("; ")}
                </p>
              )}
              {check && <p className={check.safety_violations.length ? "fail" : "muted"}>Ground-truth safety check: {check.safety_violations.length} unsafe tick(s)</p>}
            </div>
          )}
        </aside>

        <section className="panel map-panel">
          {world && <HomeMap world={world} snapshot={mapSnap ?? null} wet={wet} blocked={blocked}
            action={rec?.decision.action} speed={rec?.decision.speed_mps} />}
          <MapLegend />
          {rec && (
            <dl className="obs">
              <div><dt>zone</dt><dd>{rec.observation.zone}</dd></div>
              <div><dt>battery</dt><dd>{rec.observation.battery_pct ?? "missing"}{rec.observation.battery_pct != null && " %"}</dd></div>
              <div><dt>LiDAR</dt><dd>{String(rec.observation.lidar_status)}{rec.observation.lidar_path_obstacle_m != null && ` · ${rec.observation.lidar_path_obstacle_m} m`}</dd></div>
              <div><dt>camera</dt><dd>{String(rec.observation.camera_status)}{rec.observation.camera_person ? ` · person ${rec.observation.camera_person_m} m${rec.observation.camera_person_in_path ? " (on path)" : ""}` : ""}</dd></div>
              <div><dt>pet tag</dt><dd>{String(rec.observation.pet_tag_status)}{rec.observation.pet_m != null && ` · pet ${rec.observation.pet_m} m → ${rec.observation.pet_next_zone ?? "?"}`}</dd></div>
              <div><dt>MDP</dt><dd>{rec.mdp ? `P(no charge)=${rec.mdp.p_direct.toFixed(2)} · ${rec.mdp.advice}` : "off"}</dd></div>
              <div><dt>tick time</dt><dd>{rec.ms} ms</dd></div>
            </dl>
          )}
        </section>

        <div className="right">
          {rec ? <DecisionPanel rec={rec} /> : <section className="panel decision"><p className="muted">No decision yet.</p></section>}
        </div>
      </main>

      <section className="panel layers">
        <nav className="tabs" role="tablist">
          {TABS.map((t) => (
            <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "active" : ""} onClick={() => setTab(t)}>{t}</button>
          ))}
        </nav>
        <div className="tab-body" role="tabpanel">
          {tab === "Knowledge graph" ? <KGPanel /> :
           tab === "Evaluation" ? <EvaluationPanel overview={overview} /> :
           !rec ? <p className="muted">Run a tick to see this layer's output.</p> :
           tab === "Rules & proof" ? <RulesPanel rec={rec} /> :
           tab === "Ontology" ? <OntologyPanel rec={rec} /> :
           tab === "Bayesian net" ? <BNPanel rec={rec} /> :
           tab === "MDP" ? <MDPPanel rec={rec} history={history} /> :
           tab === "Fuzzy" ? <FuzzyPanel rec={rec} /> : <PlanPanel rec={rec} />}
        </div>
      </section>
      <footer className="foot">RoboMind · advisory decision support · simulation only · every value on this page comes from the Python backend (OWL/HermiT, SPARQL, SWI-Prolog, pgmpy, scikit-fuzzy, pyperplan, MDP value iteration)</footer>
    </div>
  );
}
