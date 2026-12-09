"""Build and EXECUTE the analysis notebooks in notebooks/ (outputs are produced by running them).

Usage: python scripts/build_notebooks.py [--no-exec]
"""

from __future__ import annotations

import sys
from pathlib import Path

import nbformat
from nbconvert.preprocessors import ExecutePreprocessor
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

ROOT = Path(__file__).resolve().parents[1]
NB_DIR = ROOT / "notebooks"
SETUP = """import sys, pathlib, warnings, json
warnings.filterwarnings("ignore")
ROOT = pathlib.Path.cwd().parent
sys.path.insert(0, str(ROOT))
import pandas as pd
pd.set_option("display.width", 160)"""

NOTEBOOKS = {
    "01_ontology_kg_rules.ipynb": [
        ("md", "# 1. Ontology, knowledge graph and rules\nHermiT results, SPARQL competency questions and a Prolog decision with its proof. "
               "All outputs below are produced by executing this notebook."),
        ("code", SETUP),
        ("code", """from robomind.ontology.reasoner import Situation, reason
res = reason(Situation(battery_pct=19, robot_zone="HALL_W", hazards=[{"type": "WetFloor", "zone": "HALL_W"}],
                       faults=["LidarFault"], charger_available=True))
print("reasoner:", res.reasoner, "| consistent:", res.consistent, "| seconds:", round(res.seconds, 2))
print("inferred classifications:")
for ind, classes in res.inferred_types.items():
    print(f"  {ind:12s} {classes}")"""),
        ("code", """from robomind.ontology.reasoner import check_inconsistency_detection
bad = check_inconsistency_detection()
print("consistent:", bad.consistent, "|", bad.error)"""),
        ("code", """from rdflib import Graph
g = Graph(); g.parse(str(ROOT / "knowledge_graph" / "kg_snapshot.ttl"), format="turtle")
print(len(g), "triples")
for q in sorted((ROOT / "knowledge_graph" / "queries").glob("cq*.rq")):
    rows = list(g.query(q.read_text(encoding="utf-8")))
    print(f"{q.stem:36s} {len(rows):3d} rows")"""),
        ("code", """q = (ROOT / "knowledge_graph" / "queries" / "cq01_hazardous_zones.rq").read_text(encoding="utf-8")
pd.DataFrame([{str(k): str(v) for k, v in r.asdict().items()} for r in g.query(q)])"""),
        ("code", """from robomind.rules.prolog_bridge import count_rules
from robomind.integration.pipeline import RoboMindPipeline
from robomind.sim.scenario import load_all
print(count_rules())
p = RoboMindPipeline({s.id: s for s in load_all()}["S03"])
rec = p.step()
print(rec["explanation"]["summary"])

def show(node, depth=0):
    label = f"{node.get('rule', node['kind'])}: {node['goal']}"
    print("  " * depth + label)
    for c in node.get("children", []):
        show(c, depth + 1)
show(rec["prolog"]["speed_proof"])
print("why not nominal:", rec["prolog"]["nominal_blocked_by"])"""),
    ],
    "02_bayesian_network.ipynb": [
        ("md", "# 2. Bayesian network: exact inference, sampling, learning\nCPTs are expert assumptions EA-1..EA-11; training data is SYNTHETIC."),
        ("code", SETUP),
        ("code", """from robomind.diagnosis.bn_model import build_model, Diagnoser, network_summary, cpd_table, d_separated
m = build_model(); s = network_summary(m)
print(s["n_nodes"], "nodes,", s["n_edges"], "edges"); print(s["edges"])"""),
        ("code", """t = cpd_table(m, "LidarObstacle")
print(t["source"]); pd.DataFrame(t["values"], index=t["states"])"""),
        ("code", """dx = Diagnoser()
cases = {"no evidence": {}, "camera sees person": {"CameraPerson": "yes"},
         "camera yes, LiDAR no": {"CameraPerson": "yes", "LidarObstacle": "no"},
         "camera yes, LiDAR yes": {"CameraPerson": "yes", "LidarObstacle": "yes"},
         "camera yes, LiDAR no, activity zone": {"CameraPerson": "yes", "LidarObstacle": "no", "ZoneActivity": "activity"},
         "pet tag detected": {"PetTag": "yes"}}
pd.DataFrame({k: dx.diagnose(v) for k, v in cases.items()}).T"""),
        ("md", "Explaining away: once the camera sees a person and the LiDAR does not, `LidarFault` rises; observing the LiDAR return as well lowers it again."),
        ("code", """print("PersonInPath ⟂ LidarFault | {} :", d_separated(m, "PersonInPath", "LidarFault", []))
print("PersonInPath ⟂ LidarFault | LidarObstacle :", d_separated(m, "PersonInPath", "LidarFault", ["LidarObstacle"]))"""),
        ("code", """pd.read_csv(ROOT / "results" / "bn" / "exact_vs_sampling.csv", comment="#").round(4)"""),
        ("code", """pd.read_csv(ROOT / "results" / "bn" / "learning.csv").round(4).head(20)"""),
    ],
    "03_fuzzy_control.ipynb": [
        ("md", "# 3. Fuzzy speed control\n14 Mamdani rules, centroid defuzzification; compared with a crisp threshold baseline."),
        ("code", SETUP),
        ("code", """from robomind.control.fuzzy_speed import FuzzySpeedController, crisp_speed, RULE_TEXT
fz = FuzzySpeedController()
rows = []
for d in [0.5, 1.0, 1.5, 2.0, 3.0, 5.0, 8.0]:
    for slip, payload in [(0.05, 1), (0.8, 1), (0.05, 8)]:
        r = fz.compute(d, slip, payload)
        rows.append({"distance": d, "P(wet)": slip, "payload kg": payload, "fuzzy": r.speed_mps,
                     "crisp": crisp_speed(d, slip, payload), "top rule": r.fired[0][0] if r.fired else "-"})
pd.DataFrame(rows)"""),
        ("code", """r = fz.compute(None, 0.1, 2)
print("missing distance -> substituted:", r.substituted, "speed", r.speed_mps)"""),
        ("code", """from IPython.display import Image
Image(str(ROOT / "results" / "fuzzy" / "fuzzy_vs_crisp.png"))"""),
    ],
    "04_planning.ipynb": [
        ("md", "# 4. PDDL planning\nProblems are generated from the knowledge-graph state and solved with pyperplan (A* + LM-cut); every plan is re-validated."),
        ("code", SETUP),
        ("code", """from robomind.planning.planner import PlanningState, plan_mission, validate_result
from robomind.sim.world import Home
w = Home()
base = dict(adjacency={k: sorted(v) for k, v in w.adjacency().items()},
            mission=[{"type": "deliver", "item": "medicine_box", "to": "LIVING", "handover_to": "res_alice"}],
            items={k: v["zone"] for k, v in w.items.items()},
            residents={k: v["zone"] for k, v in w.residents.items()}, nogo=sorted(w.nogo_zones),
            charger_zone=w.charger["zone"])
cases = {"nominal": dict(robot_zone="HALL_E", battery_pct=85),
         "J1 blocked": dict(robot_zone="DOCK", battery_pct=95, blocked=["J1"]),
         "battery 19 %": dict(robot_zone="HALL_W", battery_pct=19),
         "battery 19 %, dock down": dict(robot_zone="HALL_W", battery_pct=19, charger_ok=False),
         "32 %, MDP charge-first": dict(robot_zone="HALL_W", battery_pct=32, charge_first=True)}
for name, kw in cases.items():
    r = plan_mission(PlanningState(**{**base, **kw}))
    ok = validate_result(r)[0] if r.actions else None
    print(f"{name:26s} {r.status:13s} {len(r.actions):2d} actions  valid={ok}  {r.reason}")
    for a in r.actions: print("     ", a)"""),
    ],
    "05_mdp_extension.ipynb": [
        ("md", "# 5. Extension: Markov decision process for battery-aware mission advice\n"
               "The MDP is built from the same planning state as the PDDL problem. Detour probabilities come from the "
               "KG zone classes (expert assumptions, see `docs/extension.md`); nothing here is measured on a real robot."),
        ("code", SETUP),
        ("code", """from robomind.extension import mdp
from robomind.kg.graph import KnowledgeGraph
from robomind.ontology.reasoner import Situation, reason
from robomind.planning.planner import PlanningState, plan_mission
from robomind.sim.world import Home
w = Home()
classes = KnowledgeGraph(reason(Situation(battery_pct=80.0)).inferred_owl).zone_classes()
detour = mdp.detour_probabilities(classes)
pd.Series(detour).sort_values(ascending=False).rename("P(detour) entering zone").to_frame()"""),
        ("code", """base = dict(adjacency={k: sorted(v) for k, v in w.adjacency().items()},
            mission=[{"type": "deliver", "item": "medicine_box", "to": "LIVING", "handover_to": "res_alice"}],
            items={k: v["zone"] for k, v in w.items.items()},
            residents={k: v["zone"] for k, v in w.residents.items()}, nogo=sorted(w.nogo_zones),
            charger_zone=w.charger["zone"])
rows = []
for pct in (20, 32, 36, 38, 44, 60):
    ps = PlanningState(**{**base, "robot_zone": "HALL_W", "battery_pct": pct})
    prob = mdp.problem_from_state(ps, classes); sol = mdp.solve(prob)
    plan = plan_mission(ps)
    rows.append({"battery %": pct, "PDDL status": plan.status,
                 "P(PDDL plan completes)": round(mdp.plan_success_probability(plan.actions, prob.detour, prob.start_level), 4) if plan.actions else 0.0,
                 "P_direct": round(sol.p_direct, 4), "P(pi*)": round(sol.p_success, 4), "advice": sol.advice,
                 "VI iterations": sol.iterations})
pd.DataFrame(rows)"""),
        ("md", "At 32-36 % the deterministic planner returns a valid plan, but under the stochastic move model it completes "
               "only part of the time; the optimal policy charges first and completes with probability 1."),
        ("code", """ps = PlanningState(**{**base, "robot_zone": "HALL_W", "battery_pct": 32})
sol = mdp.solve(mdp.problem_from_state(ps, classes))
print("most likely rollout of pi*:", sol.rollout)"""),
        ("code", """pd.read_csv(ROOT / "results" / "mdp" / "monte_carlo.csv")"""),
        ("code", """pd.read_csv(ROOT / "results" / "mdp" / "sensitivity.csv")"""),
        ("code", """from IPython.display import Image
Image(str(ROOT / "results" / "mdp" / "battery_sweep.png"))"""),
    ],
    "06_evaluation.ipynb": [
        ("md", "# 6. Evaluation\nReads `results/evaluation/` (produced by `scripts/evaluate.py`) and re-runs one scenario live."),
        ("code", SETUP),
        ("code", """s = json.loads((ROOT / "results" / "evaluation" / "summary.json").read_text())
print(json.dumps(s["full_system"], indent=1)); print(s["robustness_total"])"""),
        ("code", """pd.DataFrame(s["ablation"])"""),
        ("code", """pd.DataFrame(s["explanation_rubric"])"""),
        ("code", """from IPython.display import Image
Image(str(ROOT / "results" / "evaluation" / "ablation.png"))"""),
        ("code", """from robomind.integration.pipeline import run_scenario
from robomind.integration.checks import evaluate_run, safety_violations
from robomind.sim.scenario import load_all
sc = {x.id: x for x in load_all()}["S06"]
run = run_scenario(sc)
for r in run["ticks"]:
    print(r["tick"], r["observation"]["lidar_status"], "->", r["decision"]["action"], r["decision"]["speed_mps"], "|", r["explanation"]["summary"][:90])
print(evaluate_run(run, sc.expected)["passed"], safety_violations(run))"""),
    ],
}


def main() -> None:
    NB_DIR.mkdir(exist_ok=True)
    execute = "--no-exec" not in sys.argv
    for name, cells in NOTEBOOKS.items():
        nb = new_notebook(cells=[new_markdown_cell(c) if k == "md" else new_code_cell(c) for k, c in cells])
        nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
        if execute:
            ExecutePreprocessor(timeout=900, kernel_name="python3").preprocess(nb, {"metadata": {"path": str(NB_DIR)}})
        nbformat.write(nb, NB_DIR / name)
        print("wrote", name, "(executed)" if execute else "")


if __name__ == "__main__":
    main()
