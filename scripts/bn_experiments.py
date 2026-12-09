"""Bayesian-network experiments for the report (questions 6, 7 and 8).

Outputs in results/bn/:
  bn_structure.png             network diagram
  bn_report.md                 CPT sources, independence assumptions, d-separation examples,
                               exact vs sampling table, learning table
  exact_vs_sampling.csv/.png   error of likelihood weighting and rejection sampling vs N
  learning.csv/.png            MLE vs Bayesian (BDeu) parameter error vs dataset size
  summary.json                 machine-readable summary (used by the dashboard)

Usage:  python scripts/bn_experiments.py
"""

from __future__ import annotations

import json
import sys
import time
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
warnings.filterwarnings("ignore")

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import networkx as nx  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from robomind import config  # noqa: E402
from robomind.diagnosis import learning  # noqa: E402
from robomind.diagnosis.bn_model import (CPT_SOURCES, Diagnoser, build_model, d_separated,  # noqa: E402
                                         sample_posterior)
from robomind.diagnosis.data import SITE_STATISTICS, dataset_path, generate  # noqa: E402

OUT = config.RESULTS_DIR / "bn"
SEED = config.global_seed()
N_DATA = 5000

QUERIES = {
    "Q_A": ("PersonInPath", "yes", {"CameraPerson": "yes", "LidarObstacle": "yes", "ZoneActivity": "transit"},
            "P(PersonInPath=yes | camera=yes, lidar=yes, transit hallway)  [S02-like]"),
    "Q_B": ("LidarFault", "yes", {"CameraPerson": "yes", "LidarObstacle": "no", "ZoneActivity": "transit"},
            "P(LidarFault=yes | camera=yes, lidar=no, transit hallway)  [S08-like, explaining away]"),
}

D_SEP = [
    ("CameraPerson", "LidarFault", [], "collider LidarObstacle unobserved: path blocked"),
    ("CameraPerson", "LidarFault", ["LidarObstacle"], "observing the collider LidarObstacle opens the path (explaining away)"),
    ("WheelSlip", "WetReport", ["FloorWet"], "common cause FloorWet observed: path blocked"),
    ("PersonInPath", "PetNear", ["ZoneActivity"], "common cause ZoneActivity observed: path blocked"),
    ("PersonInPath", "PetNear", ["ZoneActivity", "CollisionRisk"], "collider CollisionRisk observed: path opens again"),
]


def draw_structure(model) -> None:
    g = nx.DiGraph(model.edges())
    pos = {"ZoneActivity": (0, 3), "PersonInPath": (-1.5, 2), "PetNear": (1.5, 2), "LidarFault": (3.2, 2),
           "FloorWet": (-3.6, 2), "CameraPerson": (-2.4, 0.8), "LidarObstacle": (1.0, 0.8),
           "PetTag": (2.8, 0.8), "CollisionRisk": (-0.6, 0.8), "WetReport": (-4.4, 0.8),
           "WheelSlip": (-3.4, -0.2)}
    hidden = {"PersonInPath", "PetNear", "LidarFault", "FloorWet"}
    colors = ["#f6c177" if n in hidden else "#9ccfd8" if n != "CollisionRisk" else "#eb6f92" for n in g.nodes]
    plt.figure(figsize=(11, 5.5))
    nx.draw_networkx(g, pos, node_color=colors, node_size=2600, font_size=8, arrowsize=16, edge_color="#555")
    plt.title("RoboMind Bayesian network (orange = hidden cause, blue = evidence, red = risk summary)")
    plt.axis("off")
    plt.tight_layout()
    plt.savefig(OUT / "bn_structure.png", dpi=140)
    plt.close()


def exact_vs_sampling(model) -> pd.DataFrame:
    d = Diagnoser(model)
    rows = []
    for qid, (var, state, ev, _) in QUERIES.items():
        exact = d.posterior(var, ev)[state]
        for method in ["likelihood_weighting", "rejection"]:
            for n in [100, 300, 1000, 3000, 10000, 30000]:
                errs, secs = [], []
                for rep in range(5):
                    t = time.perf_counter()
                    est = sample_posterior(model, var, state, ev, n, method, seed=SEED + rep)
                    secs.append(time.perf_counter() - t)
                    errs.append(abs(est - exact))
                rows.append({"query": qid, "method": method, "n_samples": n, "exact": round(exact, 5),
                             "mean_abs_error": float(np.mean(errs)), "std_abs_error": float(np.std(errs)),
                             "mean_seconds": float(np.mean(secs))})
                print(f"  {qid} {method:<20} n={n:>6} err={np.mean(errs):.4f}")
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "exact_vs_sampling.csv", index=False)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    for ax, qid in zip(axes, QUERIES):
        for method, mk in [("likelihood_weighting", "o-"), ("rejection", "s--")]:
            s = df[(df["query"] == qid) & (df["method"] == method)]
            ax.errorbar(s["n_samples"], s["mean_abs_error"], yerr=s["std_abs_error"], fmt=mk, capsize=3, label=method)
        ns = np.array([100, 30000])
        ax.plot(ns, s["mean_abs_error"].iloc[0] * np.sqrt(100 / ns), ":", color="grey", label="∝ 1/√N")
        ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("number of samples N")
        ax.set_ylabel("|estimate − exact|"); ax.set_title(f"{qid}: exact = {s['exact'].iloc[0]:.4f}")
        ax.legend(fontsize=8); ax.grid(alpha=0.3)
    plt.tight_layout(); plt.savefig(OUT / "exact_vs_sampling.png", dpi=140); plt.close()
    return df


def learning_experiment(expert, data: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    reference = learning.fit(data, "mle")      # all 5000 rows: proxy for the data-generating parameters
    d_ref = Diagnoser(reference)
    rows = []
    for n in [25, 50, 100, 250, 1000, 5000]:
        for est in ["mle", "bayes"]:
            dists, extremes, qa, qb = [], [], [], []
            for rep in range(5):
                sub = data.sample(n=n, random_state=SEED + rep, replace=False) if n < len(data) else data
                m = learning.fit(sub, est, ess=10)
                dists.append(learning.model_distance(m, reference))
                extremes.append(learning.count_extreme(m))
                dm = Diagnoser(m)
                qa.append(dm.posterior("PersonInPath", QUERIES["Q_A"][2])["yes"])
                qb.append(dm.posterior("LidarFault", QUERIES["Q_B"][2])["yes"])
            # A posterior is undefined (NaN) when the learned model gives the evidence probability 0:
            # MLE never saw that combination in the small sample. Count those runs separately.
            qa_ok, qb_ok = [q for q in qa if not np.isnan(q)], [q for q in qb if not np.isnan(q)]
            rows.append({"n_rows": n, "estimator": est, "mean_cpd_error_vs_reference": float(np.mean(dists)),
                         "extreme_0_or_1_entries": float(np.mean(extremes)),
                         "Q_A_posterior": float(np.mean(qa_ok)) if qa_ok else float("nan"),
                         "Q_A_std": float(np.std(qa_ok)) if qa_ok else float("nan"),
                         "Q_A_undefined_runs": 5 - len(qa_ok),
                         "Q_B_posterior": float(np.mean(qb_ok)) if qb_ok else float("nan"),
                         "Q_B_std": float(np.std(qb_ok)) if qb_ok else float("nan"),
                         "Q_B_undefined_runs": 5 - len(qb_ok)})
            print(f"  n={n:>5} {est:<5} cpd-err={np.mean(dists):.4f} extremes={np.mean(extremes):.1f}")
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "learning.csv", index=False)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    for est, mk in [("mle", "o-"), ("bayes", "s--")]:
        s = df[df["estimator"] == est]
        axes[0].plot(s["n_rows"], s["mean_cpd_error_vs_reference"], mk, label=est.upper() if est == "mle" else "Bayesian (BDeu, ESS=10)")
        axes[1].errorbar(s["n_rows"], s["Q_B_posterior"], yerr=s["Q_B_std"], fmt=mk, capsize=3,
                         label=est.upper() if est == "mle" else "Bayesian (BDeu, ESS=10)")
    expert_qb = Diagnoser(expert).posterior("LidarFault", QUERIES["Q_B"][2])["yes"]
    axes[1].axhline(expert_qb, color="grey", ls=":", label=f"expert CPTs ({expert_qb:.3f})")
    axes[1].axhline(d_ref.posterior("LidarFault", QUERIES["Q_B"][2])["yes"], color="k", ls="-.", label="reference (n=5000)")
    axes[0].set_xscale("log"); axes[0].set_xlabel("training rows"); axes[0].set_ylabel("mean |CPT − reference|")
    axes[0].set_title("Parameter error vs data size"); axes[0].legend(); axes[0].grid(alpha=0.3)
    axes[1].set_xscale("log"); axes[1].set_xlabel("training rows"); axes[1].set_ylabel("posterior")
    axes[1].set_title("Q_B under learned parameters (mean ± sd over 5 subsets)"); axes[1].legend(fontsize=8)
    axes[1].grid(alpha=0.3)
    plt.tight_layout(); plt.savefig(OUT / "learning.png", dpi=140); plt.close()

    small = learning.fit(data.sample(n=50, random_state=SEED), "mle")
    small_b = learning.fit(data.sample(n=50, random_state=SEED), "bayes", ess=10)
    def p(m, var, state, **parents):
        return round(float(m.get_cpds(var).get_value(**{var: state}, **parents)), 3)
    params = {
        "P(CameraPerson=yes | PersonInPath=yes)": [p(expert, "CameraPerson", "yes", PersonInPath="yes"),
            p(small, "CameraPerson", "yes", PersonInPath="yes"), p(small_b, "CameraPerson", "yes", PersonInPath="yes"),
            p(reference, "CameraPerson", "yes", PersonInPath="yes")],
        "P(PersonInPath=yes | ZoneActivity=activity)": [p(expert, "PersonInPath", "yes", ZoneActivity="activity"),
            p(small, "PersonInPath", "yes", ZoneActivity="activity"), p(small_b, "PersonInPath", "yes", ZoneActivity="activity"),
            p(reference, "PersonInPath", "yes", ZoneActivity="activity")],
        "P(PetNear=yes | ZoneActivity=transit)": [p(expert, "PetNear", "yes", ZoneActivity="transit"),
            p(small, "PetNear", "yes", ZoneActivity="transit"), p(small_b, "PetNear", "yes", ZoneActivity="transit"),
            p(reference, "PetNear", "yes", ZoneActivity="transit")],
        "P(LidarFault=yes)": [p(expert, "LidarFault", "yes"), p(small, "LidarFault", "yes"),
            p(small_b, "LidarFault", "yes"), p(reference, "LidarFault", "yes")],
        "P(WetReport=yes | FloorWet=yes)": [p(expert, "WetReport", "yes", FloorWet="yes"),
            p(small, "WetReport", "yes", FloorWet="yes"), p(small_b, "WetReport", "yes", FloorWet="yes"),
            p(reference, "WetReport", "yes", FloorWet="yes")],
        "P(LidarObstacle=yes | Person=yes, Pet=no, LidarFault=yes)": [
            p(expert, "LidarObstacle", "yes", PersonInPath="yes", PetNear="no", LidarFault="yes"),
            p(small, "LidarObstacle", "yes", PersonInPath="yes", PetNear="no", LidarFault="yes"),
            p(small_b, "LidarObstacle", "yes", PersonInPath="yes", PetNear="no", LidarFault="yes"),
            p(reference, "LidarObstacle", "yes", PersonInPath="yes", PetNear="no", LidarFault="yes")],
    }
    return df, params


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    expert = build_model()
    path = Path(dataset_path(N_DATA))
    if path.exists():
        data = pd.read_csv(path)
    else:
        print(f"generating {N_DATA} SYNTHETIC rows from the simulator ...")
        path.parent.mkdir(parents=True, exist_ok=True)
        data = generate(N_DATA)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(f"# SYNTHETIC data generated by robomind.diagnosis.data.generate(n={N_DATA}, seed={SEED})\n")
            data.to_csv(fh, index=False)
    if data.columns[0].startswith("#"):
        data = pd.read_csv(path, comment="#")

    draw_structure(expert)
    if (OUT / "exact_vs_sampling.csv").exists() and "--resample" not in sys.argv:
        print("exact vs sampling: reusing results/bn/exact_vs_sampling.csv (pass --resample to recompute, ~10 min)")
        evs = pd.read_csv(OUT / "exact_vs_sampling.csv")
    else:
        print("exact vs sampling ...")
        evs = exact_vs_sampling(expert)
    print("parameter learning ...")
    lrn, params = learning_experiment(expert, data)
    dsep = [{"a": a, "b": b, "given": g, "d_separated": d_separated(expert, a, b, g), "why": w} for a, b, g, w in D_SEP]

    md = ["# Bayesian network experiments (generated by scripts/bn_experiments.py)", "",
          f"Network: {len(expert.nodes())} nodes, {len(expert.edges())} edges. Seed {SEED}. "
          f"Training data: {N_DATA} SYNTHETIC simulator rows (`{path.relative_to(config.ROOT)}`).", "",
          "![structure](bn_structure.png)", "", "## CPT sources (stated expert assumptions)", ""]
    md += [f"- **{k}** — {v}" for k, v in CPT_SOURCES.items()]
    md += ["", "## Independence assumptions", "",
           "Each node is conditionally independent of its non-descendants given its parents (local Markov property). In particular:",
           "- the four hidden causes are independent a priori, except PersonInPath and PetNear, which share the parent ZoneActivity;",
           "- every sensor depends only on the cause(s) it measures (camera ⟂ everything else | PersonInPath);",
           "- WetReport and WheelSlip are independent given FloorWet (two independent measurement channels).", "",
           "## d-separation examples", "", "| A | B | given | d-separated? | reason |", "|---|---|---|---|---|"]
    md += [f"| {r['a']} | {r['b']} | {', '.join(r['given']) or '∅'} | **{r['d_separated']}** | {r['why']} |" for r in dsep]
    md += ["", "## Exact (variable elimination) vs sampling", ""]
    md += [f"- **{q}**: {v[3]}" for q, v in QUERIES.items()]
    md += ["", "![exact vs sampling](exact_vs_sampling.png)", "",
           "| query | method | N | exact | mean abs error | sd | seconds |", "|---|---|---|---|---|---|---|"]
    md += [f"| {r.query} | {r.method} | {r.n_samples} | {r.exact:.4f} | {r.mean_abs_error:.4f} | {r.std_abs_error:.4f} | {r.mean_seconds:.3f} |"
           for r in evs.itertuples()]
    md += ["", "## Learning parameters from small data", "",
           "Reference = MLE on all 5000 rows. Each cell averages 5 random subsets.", "",
           "![learning](learning.png)", "",
           "| rows | estimator | mean CPT error vs reference | entries exactly 0 or 1 | Q_A | Q_B |", "|---|---|---|---|---|---|"]
    def fmt(mean, sd, undefined):
        if undefined == 5:
            return "undefined in 5/5 runs (P(evidence)=0)"
        txt = f"{mean:.3f} ± {sd:.3f}"
        return txt + (f" ({undefined}/5 runs undefined)" if undefined else "")
    md += [f"| {r.n_rows} | {r.estimator} | {r.mean_cpd_error_vs_reference:.4f} | {r.extreme_0_or_1_entries:.1f} | "
           f"{fmt(r.Q_A_posterior, r.Q_A_std, r.Q_A_undefined_runs)} | {fmt(r.Q_B_posterior, r.Q_B_std, r.Q_B_undefined_runs)} |"
           for r in lrn.itertuples()]
    md += ["", "Note: the reference is the MLE fit on all rows, which favours MLE in the error column; the "
           "Bayesian estimator's advantage is that it never produces 0/1 entries or undefined posteriors."]
    md += ["", "### Selected parameters: expert vs learned", "",
           "| parameter | expert assumption | MLE, 50 rows | Bayesian, 50 rows | MLE, 5000 rows |", "|---|---|---|---|---|"]
    md += [f"| {k} | {v[0]} | {v[1]} | {v[2]} | {v[3]} |" for k, v in params.items()]
    md += ["", f"Synthetic world statistics used by the data generator: `{json.dumps(SITE_STATISTICS)}`"]
    (OUT / "bn_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    # undefined posteriors (P(evidence)=0 under small-sample MLE) are written as JSON null, not NaN
    learning_records = [{k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in r.items()}
                        for r in lrn.to_dict("records")]
    (OUT / "summary.json").write_text(json.dumps({
        "d_separation": dsep, "exact_vs_sampling": evs.to_dict("records"),
        "learning": learning_records, "selected_parameters": params}, indent=1, allow_nan=False), encoding="utf-8")
    print(f"written to {OUT.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
