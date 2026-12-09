"""MDP extension evidence for the report (docs/extension.md).

Outputs in results/mdp/:
  battery_sweep.csv/.png     P(complete) of the PDDL plan, of going directly, and of the optimal
                             policy pi*, against the starting battery (S05 mission)
  sensitivity.csv            the same at 32 % battery when all detour probabilities are scaled
  convergence.png            Bellman residual per value-iteration sweep
  monte_carlo.csv            exact probabilities checked against 20 000 simulated episodes
  scenarios.csv              MDP advice vs PDDL plan status at tick 0 of every scenario
  mdp_report.md, summary.json

The detour probabilities are taken from the knowledge graph (ontology classes of each zone).
Usage:  python scripts/mdp_experiments.py
"""

from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
warnings.filterwarnings("ignore")

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from robomind import config  # noqa: E402
from robomind.extension import mdp  # noqa: E402
from robomind.kg.graph import KnowledgeGraph  # noqa: E402
from robomind.ontology.reasoner import Situation, reason  # noqa: E402
from robomind.planning.planner import PlanningState, battery_level, plan_mission  # noqa: E402
from robomind.sim.scenario import load_all  # noqa: E402
from robomind.sim.world import Home  # noqa: E402

OUT = config.RESULTS_DIR / "mdp"
SEED = config.global_seed()
MISSION = [{"type": "deliver", "item": "medicine_box", "to": "LIVING", "handover_to": "res_alice"}]


def base_state(w: Home, **kw) -> PlanningState:
    base = dict(adjacency={k: sorted(v) for k, v in w.adjacency().items()}, mission=MISSION,
                items={k: v["zone"] for k, v in w.items.items()},
                residents={k: v["zone"] for k, v in w.residents.items()}, nogo=sorted(w.nogo_zones),
                charger_zone=w.charger["zone"])
    return PlanningState(**{**base, **kw})


def simulate(prob: mdp.MDPProblem, policy_fn, rng, n: int, rw: dict) -> float:
    """Monte Carlo episodes of the stochastic move model; returns the completion rate."""
    ok = 0
    for _ in range(n):
        s, steps = (prob.start_zone, prob.start_level, prob.start_stage), 0
        while s not in (mdp.DONE, mdp.STRANDED) and steps < 400:
            a = policy_fn(s, steps)
            if a is None:
                break
            outs = mdp.transitions(prob, s, a, rw)
            k = rng.choice(len(outs), p=[o[0] for o in outs])
            s, steps = outs[k][1], steps + 1
        ok += s == mdp.DONE
    return ok / n


def plan_policy(actions: list[str]):
    """Turn a PDDL action list into the equivalent MDP action sequence (open loop)."""
    seq = []
    for a in actions:
        p = a.split()
        if p[0] == "move":
            seq.append(f"move {p[3].upper()}")
        elif p[0] == "pick":
            seq.append("pick")
        elif p[0] in ("hand-over", "place"):
            seq.append("deliver")
        elif p[0] == "charge":
            seq.append("charge")
    return lambda s, i: seq[i] if i < len(seq) else None


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    w = Home()
    kg = KnowledgeGraph(reason(Situation(battery_pct=80.0)).inferred_owl)
    classes = kg.zone_classes()
    st = mdp.mdp_settings()
    rw = st["reward"]
    thr = mdp.threshold()
    detour = mdp.detour_probabilities(classes)

    # 1. battery sweep (S05 mission from the west hallway)
    rows = []
    for pct in range(16, 62, 2):
        ps = base_state(w, robot_zone="HALL_W", battery_pct=pct)
        prob = mdp.problem_from_state(ps, classes)
        sol = mdp.solve(prob, st)
        plan = plan_mission(ps, name="mdp_sweep")
        p_plan = mdp.plan_success_probability(plan.actions, prob.detour, prob.start_level) if plan.actions else 0.0
        rows.append({"battery_pct": pct, "level": prob.start_level, "pddl_status": plan.status,
                     "pddl_length": len(plan.actions), "P_pddl_plan": round(p_plan, 4),
                     "P_direct": round(sol.p_direct, 4), "P_pi_star": round(sol.p_success, 4),
                     "advice": sol.advice, "V_start": round(sol.v_start, 2)})
        print(f"  {pct:>3}% b{prob.start_level:<2} plan={plan.status:<12} P_plan={p_plan:.3f} "
              f"P_direct={sol.p_direct:.3f} P_pi*={sol.p_success:.3f} {sol.advice}")
    sweep = pd.DataFrame(rows)
    sweep.to_csv(OUT / "battery_sweep.csv", index=False)
    plt.figure(figsize=(9, 4.5))
    plt.plot(sweep.battery_pct, sweep.P_pddl_plan, "o-", label="deterministic PDDL plan, executed open-loop")
    plt.plot(sweep.battery_pct, sweep.P_direct, "s--", label="best policy without charging (P_direct)")
    plt.plot(sweep.battery_pct, sweep.P_pi_star, "^-", label="optimal MDP policy π* (may charge)")
    plt.axhline(thr, color="grey", ls=":", label=f"risk threshold {thr}")
    for _, r in sweep[sweep.advice == "charge_first"].iterrows():
        plt.axvspan(r.battery_pct - 1, r.battery_pct + 1, color="#f6c177", alpha=0.25, lw=0)
    plt.xlabel("starting battery (%)  [shaded: π* charges first]"); plt.ylabel("P(mission completed)")
    plt.title("Medicine-box fetch from the west hallway: deterministic plan vs MDP")
    plt.legend(fontsize=8); plt.grid(alpha=0.3); plt.tight_layout()
    plt.savefig(OUT / "battery_sweep.png", dpi=140); plt.close()

    # 2. sensitivity to the detour assumption (EA-12) at the S05 battery level
    sens = []
    for scale in [0.0, 0.25, 0.5, 1.0, 1.5, 2.0]:
        scaled = {**st, "detour_prob": {k: v * scale for k, v in st["detour_prob"].items()}}
        prob = mdp.problem_from_state(base_state(w, robot_zone="HALL_W", battery_pct=32), classes, settings=scaled)
        sol = mdp.solve(prob, scaled)
        sens.append({"detour_scale": scale, "P_direct": round(sol.p_direct, 4), "P_pi_star": round(sol.p_success, 4),
                     "advice": sol.advice, "first_action": sol.policy.get(sol.start)})
    sens_df = pd.DataFrame(sens)
    sens_df.to_csv(OUT / "sensitivity.csv", index=False)

    # 3. value-iteration convergence
    hist: list[float] = []
    prob05 = mdp.problem_from_state(base_state(w, robot_zone="HALL_W", battery_pct=32), classes)
    mdp.value_iteration(prob05, st, history=hist)
    plt.figure(figsize=(7, 3.8))
    plt.semilogy(range(1, len(hist) + 1), [max(h, 1e-16) for h in hist], "o-")
    plt.xlabel("sweep"); plt.ylabel("max |V_k − V_{k−1}|"); plt.title("Value iteration convergence (S05)")
    plt.grid(alpha=0.3); plt.tight_layout(); plt.savefig(OUT / "convergence.png", dpi=140); plt.close()

    # 4. Monte Carlo check of the exact probabilities (S05)
    rng = np.random.default_rng(SEED)
    sol05 = mdp.solve(prob05, st)
    plan05 = plan_mission(base_state(w, robot_zone="HALL_W", battery_pct=32), name="mdp_mc")
    n = 20000
    mc = [
        {"policy": "PDDL plan (open loop)", "exact": round(mdp.plan_success_probability(plan05.actions, prob05.detour, prob05.start_level), 4),
         "monte_carlo": round(simulate(prob05, plan_policy(plan05.actions), rng, n, rw), 4), "episodes": n},
        {"policy": "optimal policy pi*", "exact": round(sol05.p_success, 4),
         "monte_carlo": round(simulate(prob05, lambda s, i: sol05.policy.get(s), rng, n, rw), 4), "episodes": n},
    ]
    for r in mc:
        r["abs_difference"] = round(abs(r["exact"] - r["monte_carlo"]), 4)
        r["3_sigma"] = round(3 * np.sqrt(max(r["exact"] * (1 - r["exact"]), 1e-12) / n), 4)
    mc_df = pd.DataFrame(mc)
    mc_df.to_csv(OUT / "monte_carlo.csv", index=False)

    # 5. every scenario at tick 0: MDP advice vs deterministic plan
    sc_rows = []
    for sc in load_all():
        zone = w.zone_of(tuple(sc.robot["cell"]))
        blocked = sorted({h.zone for h in sc.hazards if h.type == "BlockedPassage" and h.reported})
        wet = sorted({h.zone for h in sc.hazards if h.type == "WetFloor" and h.reported})
        holding = sc.robot.get("holding")
        items = {k: v["zone"] for k, v in w.items.items() if k != holding}
        ps = PlanningState(robot_zone=zone, battery_pct=sc.robot["battery_pct"],
                           adjacency={k: sorted(v) for k, v in w.adjacency().items()}, mission=sc.mission,
                           items=items, holding=holding, blocked=blocked, charger_ok=sc.charger_available,
                           residents={k: v["zone"] for k, v in w.residents.items()}, nogo=sorted(w.nogo_zones),
                           charger_zone=w.charger["zone"])
        prob = mdp.problem_from_state(ps, classes, wet)
        sol = mdp.solve(prob, st)
        plan = plan_mission(ps, name=f"mdp_{sc.id}")
        sc_rows.append({"scenario": sc.id, "battery_pct": sc.robot["battery_pct"], "level": battery_level(ps.battery_pct),
                        "pddl_status": plan.status, "P_direct": round(sol.p_direct, 4),
                        "P_pi_star": round(sol.p_success, 4), "mdp_advice": sol.advice,
                        "charge_first_requested": sol.advice == "charge_first" and sol.p_direct < thr and ps.charger_ok})
    sc_df = pd.DataFrame(sc_rows)
    sc_df.to_csv(OUT / "scenarios.csv", index=False)

    md = ["# MDP extension results (generated by scripts/mdp_experiments.py)", "",
          f"Value iteration over (zone, battery level, mission stage): {len(mdp.states(prob05))} non-terminal "
          f"states for a one-task mission; discount {st['discount']}; rewards {json.dumps(rw)}.", "",
          "Detour probabilities per zone, derived from the ontology classes in the knowledge graph (EA-12):", "",
          "| zone | classes used | P(detour) |", "|---|---|---|"]
    md += [f"| {z} | {', '.join(c for c in classes[z] if c in ('ResidentActivityZone', 'TransitZone', 'NarrowPassage'))} | {p} |"
           for z, p in sorted(detour.items())]
    md += ["", "## Deterministic plan vs MDP across starting battery", "",
           "Mission: fetch the medicine box from the bathroom and hand it to Alice in the living room, starting "
           "in the west hallway (the S05 mission). The PDDL planner assumes every move costs exactly one level "
           "(3 %); the MDP adds detours.", "", "![battery sweep](battery_sweep.png)", "",
           "| battery % | level | PDDL status | P(PDDL plan completes) | P_direct | P(π* completes) | MDP advice |",
           "|---|---|---|---|---|---|---|"]
    md += [f"| {r.battery_pct} | b{r.level} | {r.pddl_status} | {r.P_pddl_plan:.3f} | {r.P_direct:.3f} | {r.P_pi_star:.3f} | {r.advice} |"
           for r in sweep.itertuples()]
    md += ["", "## Sensitivity to the detour assumption (32 % battery)", "",
           "| detour scale | P_direct | P(π* completes) | advice | first action |", "|---|---|---|---|---|"]
    md += [f"| ×{r.detour_scale} | {r.P_direct:.3f} | {r.P_pi_star:.3f} | {r.advice} | {r.first_action} |" for r in sens_df.itertuples()]
    md += ["", "## Value iteration convergence", "", f"{len(hist)} sweeps to a residual below 1e-9.", "",
           "![convergence](convergence.png)", "", "## Monte Carlo check of the exact probabilities (S05)", "",
           "| policy | exact | Monte Carlo | |difference| | 3σ sampling bound | episodes |", "|---|---|---|---|---|---|"]
    md += [f"| {r.policy} | {r.exact:.4f} | {r.monte_carlo:.4f} | {r.abs_difference:.4f} | {r._6:.4f} | {r.episodes} |"
           for r in mc_df.itertuples()]
    md += ["", "## All scenarios at tick 0", "",
           "| scenario | battery % | level | PDDL status | P_direct | P(π* completes) | MDP advice | charge-first re-plan |",
           "|---|---|---|---|---|---|---|---|"]
    md += [f"| {r.scenario} | {r.battery_pct} | b{r.level} | {r.pddl_status} | {r.P_direct:.3f} | {r.P_pi_star:.3f} | "
           f"{r.mdp_advice} | {r.charge_first_requested} |" for r in sc_df.itertuples()]
    (OUT / "mdp_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (OUT / "summary.json").write_text(json.dumps({
        "detour": detour, "battery_sweep": sweep.to_dict("records"), "sensitivity": sens_df.to_dict("records"),
        "convergence": hist, "monte_carlo": mc_df.to_dict("records"), "scenarios": sc_df.to_dict("records")},
        indent=1, default=str), encoding="utf-8")
    for p in (config.RUNS_DIR / "plans").glob("mdp_*"):
        p.unlink(missing_ok=True)
    print(mc_df.to_string(index=False))
    print(sc_df.to_string(index=False))
    print(f"written to {OUT.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
