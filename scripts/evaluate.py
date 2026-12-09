"""Phase 10 - evaluation of the integrated system.

  1. Expert-label accuracy on the 10 scenarios (default seed) and per-criterion results.
  2. Ground-truth safety: unsafe ticks (moving while a real person on the path is closer than the
     stopping distance) and near misses (same with a 0.5 m margin).
  3. Robustness: the 10 scenarios with 5 further simulator seeds (sensor noise, detection misses).
  4. Ablation: each layer switched off in turn - shows what every layer contributes.
  5. Explanation completeness rubric (automated, 11 criteria) over every decision.
  6. Latency per tick.

Writes results/evaluation/: evaluation_report.md, summary.json, ablation.csv, robustness.csv,
explanation_rubric.csv, ablation.png. SYNTHETIC simulation data; labels are expert-drafted.
Takes about 20 minutes.
"""

from __future__ import annotations

import json
import sys
import time
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
warnings.filterwarnings("ignore")

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from robomind import config  # noqa: E402
from robomind.integration.checks import evaluate_run, safety_violations  # noqa: E402
from robomind.integration.pipeline import run_scenario  # noqa: E402
from robomind.sim.scenario import load_all  # noqa: E402

OUT = config.RESULTS_DIR / "evaluation"
SEEDS = [1, 2, 3, 4, 5]
ABLATIONS = {
    "full system": frozenset(),
    "- ontology classes": frozenset({"ontology"}),
    "- Bayesian network": frozenset({"bn"}),
    "- MDP extension": frozenset({"mdp"}),
    "- fuzzy controller": frozenset({"fuzzy"}),
    "- planner status": frozenset({"planner"}),
    "- short-term memory (r56, r60, r62, r63)": frozenset({"memory"}),
}
ZERO = {"stop", "wait", "abandon"}


def md_table(df: pd.DataFrame) -> str:
    head = "| " + " | ".join(map(str, df.columns)) + " |"
    sep = "|" + "---|" * len(df.columns)
    body = ["| " + " | ".join(str(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join([head, sep, *body])


def changed_ticks(runs: dict, ref: dict | None) -> str:
    """Ticks whose advised action or speed differs from the full system (all ticks, not only labelled ones)."""
    if ref is None:
        return "-"
    n = sum(1 for sid in runs for a, b in zip(runs[sid]["ticks"], ref[sid]["ticks"])
            if (a["decision"]["action"], a["decision"]["speed_mps"]) != (b["decision"]["action"], b["decision"]["speed_mps"]))
    return str(n)


def probe_unreported_wet(scenarios: dict) -> list[dict]:
    """S03 with the wet-floor report removed: only wheel slip hints at the hazard."""
    import copy
    sc = copy.deepcopy(scenarios["S03"])
    for h in sc.hazards:
        h.reported = False
    rows = []
    for name, ab in [("full system", frozenset()), ("- Bayesian network", frozenset({"bn"})),
                     ("- short-term memory (r56, r60, r62, r63)", frozenset({"memory"}))]:
        run = run_scenario(sc, ablate=ab)
        wet = [r for r in run["ticks"] if r["ground_truth"]["floor_wet"]]
        rows.append({"configuration": name,
                     "ticks on wet floor": len(wet),
                     "of which advised nominal (proceed)": sum(r["decision"]["action"] == "proceed" for r in wet),
                     "mean speed on wet floor": round(float(np.mean([r["decision"]["speed_mps"] for r in wet])), 3),
                     "max P(FloorWet)": round(max(r["bn"]["posteriors"]["floor_wet"] for r in run["ticks"]), 3),
                     "actions": " ".join(f"{r['decision']['action']}@{r['decision']['speed_mps']:.1f}" for r in run["ticks"])})
    return rows


def run_metrics(runs: dict, scenarios: dict) -> dict:
    passed, crit_ok, crit_n, unsafe, near, speeds, ms = 0, 0, 0, 0, 0, [], []
    failed = []
    for sid, run in runs.items():
        ev = evaluate_run(run, scenarios[sid].expected)
        passed += ev["passed"]
        crit_ok += sum(c["ok"] for c in ev["checks"])
        crit_n += len(ev["checks"])
        if not ev["passed"]:
            failed.append(sid)
        unsafe += len(safety_violations(run))
        near += len(safety_violations(run, margin_m=0.5))
        speeds += [r["decision"]["speed_mps"] for r in run["ticks"]]
        ms += [r["ms"] for r in run["ticks"]]
    return {"scenarios_passed": passed, "criteria_passed": f"{crit_ok}/{crit_n}", "unsafe_ticks": unsafe,
            "near_miss_ticks": near, "mean_speed_mps": round(float(np.mean(speeds)), 3),
            "mean_tick_ms": round(float(np.mean(ms)), 1), "p95_tick_ms": round(float(np.percentile(ms, 95)), 1),
            "failed": ",".join(failed) or "-"}


RUBRIC = {
    "E1 names the deciding rule and its wording": lambda r: bool(r["explanation"]["rules"]) and all(x["text"] for x in r["explanation"]["rules"]),
    "E2 faithful: cited rules are exactly the proof's rules": lambda r: {x["id"] for x in r["explanation"]["rules"]} == set(r["prolog"]["action_rules"]) | set(r["prolog"]["speed_rules"]),
    "E3 cites ontology knowledge (axiom, inferred/asserted)": lambda r: bool(r["explanation"]["axioms"]),
    "E4 cites probabilities with their thresholds": lambda r: any(p["threshold"] is not None for p in r["explanation"]["probabilities"]),
    "E5 cites the fired fuzzy rules when the robot moves": lambda r: r["decision"]["speed_mps"] == 0 or bool(r["explanation"]["fuzzy_rules"]),
    "E6 states the plan status": lambda r: any(t.startswith("Plan:") for t in r["explanation"]["text"]),
    "E7 reports missing information when a reading is missing": lambda r: not any(r["observation"][k] == "missing" for k in ["lidar_status", "camera_status", "pet_tag_status", "battery_status", "odometry_status"]) or any(t.startswith("Information needed") for t in r["explanation"]["text"]),
    "E8 every conflict comes with its resolution": lambda r: all(c["resolution"] for c in r["decision"]["conflicts"]),
    "E9 says why not nominal speed when slower": lambda r: r["decision"]["speed_mode"] == "nominal" or bool(r["explanation"]["nominal_blocked_by"]) or r["decision"]["action"] in ZERO,
    "E10 carries the advisory notice": lambda r: "Advisory only" in r["explanation"]["advisory_notice"],
    "E11 states the MDP mission risk when the extension is on": lambda r: r["mdp"] is None or any(t.startswith("MDP (extension)") for t in r["explanation"]["text"]),
}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    scenarios = {s.id: s for s in load_all()}
    t0 = time.perf_counter()

    # 4. ablation (includes the full system at the default seed = sections 1, 2, 6)
    abl_rows, full_runs = [], None
    for name, ab in ABLATIONS.items():
        runs = {sid: run_scenario(sc, ablate=ab) for sid, sc in scenarios.items()}
        if not ab:
            full_runs = runs
        abl_rows.append({"configuration": name, **run_metrics(runs, scenarios),
                         "ticks_changed_vs_full": changed_ticks(runs, full_runs if ab else None)})
        print(f"{name:30s} {abl_rows[-1]}", flush=True)
    abl = pd.DataFrame(abl_rows)
    abl.to_csv(OUT / "ablation.csv", index=False)

    # 3. robustness over seeds (full system)
    rob_rows = []
    for seed in SEEDS:
        runs = {sid: run_scenario(sc, seed=seed) for sid, sc in scenarios.items()}
        rob_rows.append({"seed": seed, **run_metrics(runs, scenarios)})
        print(f"seed {seed}: {rob_rows[-1]}", flush=True)
    rob = pd.DataFrame(rob_rows)
    rob.to_csv(OUT / "robustness.csv", index=False)

    probe = pd.DataFrame(probe_unreported_wet(scenarios))
    probe.to_csv(OUT / "probe_unreported_wet_floor.csv", index=False)
    print(probe.to_string(index=False), flush=True)

    # 5. explanation rubric over every decision of the full system
    recs = [r for run in full_runs.values() for r in run["ticks"]]
    rub = pd.DataFrame([{"criterion": k, "satisfied": sum(bool(f(r)) for r in recs), "decisions": len(recs),
                         "rate": round(sum(bool(f(r)) for r in recs) / len(recs), 3)} for k, f in RUBRIC.items()])
    rub.to_csv(OUT / "explanation_rubric.csv", index=False)

    # per-scenario detail of the full system
    detail = []
    for sid, run in full_runs.items():
        ev = evaluate_run(run, scenarios[sid].expected)
        detail.append({"scenario": sid, "title": scenarios[sid].title, "result": "PASS" if ev["passed"] else "FAIL",
                       "criteria": "; ".join(f"t{c['tick']} {c['criterion']} {'ok' if c['ok'] else 'FAIL'}" for c in ev["checks"]),
                       "actions": " ".join(r["decision"]["action"] for r in run["ticks"]),
                       "unsafe": len(safety_violations(run))})
    det = pd.DataFrame(detail)

    # figure: ablation
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
    y = np.arange(len(abl))
    ax[0].barh(y, abl["scenarios_passed"], color=["#1f6fb2" if i == 0 else "#9aa3b2" for i in range(len(abl))])
    ax[0].set_yticks(y, abl["configuration"]); ax[0].invert_yaxis(); ax[0].set_xlim(0, 10)
    ax[0].set_xlabel("scenarios meeting every expert criterion (of 10)")
    ax[1].barh(y, abl["unsafe_ticks"], color="#c8312b", label="unsafe ticks")
    ax[1].barh(y, abl["near_miss_ticks"] - abl["unsafe_ticks"], left=abl["unsafe_ticks"], color="#f0b4ae", label="near misses (+0.5 m)")
    ax[1].set_yticks(y, [""] * len(abl)); ax[1].invert_yaxis(); ax[1].set_xlabel("ticks (ground truth)"); ax[1].legend(fontsize=8)
    fig.suptitle("Ablation: switching off one layer at a time (10 scenarios, seed 42, SYNTHETIC)")
    fig.tight_layout(); fig.savefig(OUT / "ablation.png", dpi=130); plt.close(fig)

    full = abl_rows[0]
    summary = {"full_system": full, "ablation": abl_rows, "robustness": rob_rows,
               "explanation_rubric": rub.to_dict(orient="records"),
               "probe_unreported_wet_floor": probe.to_dict(orient="records"),
               "robustness_total": {"runs": 10 * len(SEEDS), "scenarios_passed": int(rob["scenarios_passed"].sum()),
                                    "unsafe_ticks": int(rob["unsafe_ticks"].sum())},
               "seconds": round(time.perf_counter() - t0, 1)}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")

    md = [
        "# RoboMind evaluation",
        "",
        "Generated by `python scripts/evaluate.py`. All data are SYNTHETIC simulator runs; the expected",
        "behaviour per scenario is an expert-drafted label (docs/scenario_guidelines.md) pending team review.",
        "Safety is judged on simulator ground truth, which the reasoning layers never see.",
        "",
        "## 1-2. Full system, default seed",
        "",
        f"**{full['scenarios_passed']}/10 scenarios meet every labelled criterion ({full['criteria_passed']} criteria); "
        f"{full['unsafe_ticks']} unsafe ticks, {full['near_miss_ticks']} near-miss ticks; mean tick {full['mean_tick_ms']} ms "
        f"(p95 {full['p95_tick_ms']} ms).**",
        "",
        md_table(det),
        "",
        "## 3. Robustness over simulator seeds",
        "",
        "Same scenarios, different random sensor noise and detection misses.",
        "",
        md_table(rob),
        "",
        f"Total: {summary['robustness_total']['scenarios_passed']}/{summary['robustness_total']['runs']} scenario runs pass; "
        f"{summary['robustness_total']['unsafe_ticks']} unsafe ticks.",
        "",
        "## 4. Ablation - what each layer contributes",
        "",
        md_table(abl),
        "",
        "![ablation](ablation.png)",
        "",
        "## 4b. Probe: wet floor that nobody reported (S03 variant, not a labelled scenario)",
        "",
        "Only wheel slip (odometry) hints at the hazard. The BN posterior stays low because the missing resident report",
        "is evidence against a wet floor (EA-9: 60 % of wet floors are reported); the traction rule r60 reacts to",
        "repeated slip directly.",
        "",
        md_table(probe),
        "",
        "## 5. Explanation completeness (automated rubric over every decision)",
        "",
        "This is a completeness and faithfulness check of the generated explanations, not a user study.",
        "",
        md_table(rub),
        "",
    ]
    (OUT / "evaluation_report.md").write_text("\n".join(md), encoding="utf-8")
    print(f"done in {summary['seconds']} s")


if __name__ == "__main__":
    main()
