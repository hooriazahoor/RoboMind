"""EXTENSION experiments: person-presence HMM (filtering, smoothing, Viterbi, learning).

Writes results/hmm/: hmm_report.md, comparison.csv, parameters.json, example_episode.png, s08_trace.csv
All data is SYNTHETIC (simulator episodes, robomind/extension/hmm_data.py). Train seed 42, test seed 43.
"""

from __future__ import annotations

import json
import sys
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
from robomind.extension.hmm import (PersonHMM, baum_welch, fit_supervised, single_tick_posteriors)  # noqa: E402
from robomind.extension.hmm_data import EPISODE_STATS, generate_episodes  # noqa: E402

OUT = config.RESULTS_DIR / "hmm"
POSSIBLE = config.load_settings()["bn_thresholds"]["person_possible"]


def md_table(df: pd.DataFrame) -> str:
    head = "| " + " | ".join(map(str, df.columns)) + " |"
    sep = "|" + "---|" * len(df.columns)
    body = ["| " + " | ".join("" if pd.isna(v) else str(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join([head, sep, *body])


def tick_labels(eps):
    st = np.array([s == "present" for e in eps for s in e["states"]])
    prev = np.array([i > 0 and e["states"][i - 1] == "present" for e in eps for i in range(len(e["states"]))])
    cam = np.array([o[0] for e in eps for o in e["obs"]])
    return st, st & ~prev, st & prev & (cam != "detect"), cam


def evaluate(model: PersonHMM, eps, name: str) -> list[dict]:
    st, onset, blind, cam = tick_labels(eps)
    single = np.concatenate([single_tick_posteriors(model, e["obs"]) for e in eps])
    filt = np.concatenate([model.forward(e["obs"])[0][:, 1] for e in eps])
    smooth = np.concatenate([model.smooth(e["obs"])[:, 1] for e in eps])
    vit = np.concatenate([[s == "present" for s in model.viterbi(e["obs"])] for e in eps])
    rows = []
    for method, p, online in [("single-tick (no memory)", single, True), ("HMM filter", filt, True),
                              ("union: camera rule + single + filter", np.maximum(single, filt), True),
                              ("HMM smoother (offline)", smooth, False), ("Viterbi (offline)", vit.astype(float), False)]:
        flag = (p >= POSSIBLE) | (cam == "detect") if online else p >= 0.5
        rows.append({
            "parameters": name, "method": method, "online": online,
            "accuracy@0.5": round(float(((p >= 0.5) == st).mean()), 4),
            "brier": round(float(((p - st) ** 2).mean()), 4),
            "flag_rate_onset": round(float(flag[onset].mean()), 3),
            "flag_rate_present_no_camera_hit": round(float(flag[blind].mean()), 3),
            "false_flag_rate": round(float(flag[~st].mean()), 4),
        })
    return rows


def s08_trace(model: PersonHMM) -> pd.DataFrame:
    from robomind.integration.pipeline import run_scenario
    from robomind.sim.scenario import load_all
    sc = {s.id: s for s in load_all()}["S08"]
    run = run_scenario(sc)
    rows = []
    for r in run["ticks"]:
        h = r.get("hmm") or {}
        rows.append({"tick": r["tick"], "truth_person_m": r["ground_truth"]["person_path_m"],
                     "camera": h.get("observation", {}).get("camera"), "lidar": h.get("observation", {}).get("lidar"),
                     "single_tick_p": h.get("single_tick_p_present"), "hmm_filter_p": h.get("p_present"),
                     "bn_p_person": r["bn"]["posteriors"]["person_in_path"],
                     "decision": f"{r['decision']['action']}@{r['decision']['speed_mps']}"})
    return pd.DataFrame(rows)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    train, test = generate_episodes(300, seed=42), generate_episodes(200, seed=43)
    expert = PersonHMM.expert()
    sup = fit_supervised(train)
    bw, ll_hist = baum_welch([{"obs": e["obs"]} for e in train])

    rows = evaluate(expert, test, "expert") + evaluate(sup, test, "supervised MLE") + evaluate(bw, test, "Baum-Welch")
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "comparison.csv", index=False)
    params = {"expert": expert.to_dict(), "supervised": sup.to_dict(), "baum_welch": bw.to_dict(),
              "baum_welch_log_likelihood": [round(x, 2) for x in ll_hist], "episode_stats": EPISODE_STATS}
    (OUT / "parameters.json").write_text(json.dumps(params, indent=1), encoding="utf-8")

    # example episode with a person and a camera miss
    st_list = [e for e in test if "present" in e["states"] and any(
        s == "present" and o[0] != "detect" for s, o in zip(e["states"], e["obs"]))]
    ep = st_list[0] if st_list else test[0]
    t = np.arange(len(ep["obs"]))
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.fill_between(t, 0, [s == "present" for s in ep["states"]], step="mid", alpha=0.15, color="k",
                    label="ground truth: person on path")
    ax.step(t, single_tick_posteriors(expert, ep["obs"]), where="mid", label="single-tick posterior")
    ax.step(t, expert.forward(ep["obs"])[0][:, 1], where="mid", label="HMM filter (online)")
    ax.step(t, expert.smooth(ep["obs"])[:, 1], where="mid", ls="--", label="HMM smoother (offline)")
    ax.axhline(POSSIBLE, color="r", lw=0.8, ls=":", label=f"precaution threshold {POSSIBLE}")
    for i, (c, l) in enumerate(ep["obs"]):
        ax.text(i, 1.04, {"detect": "C", "none": "·", "missing": "?"}[c], ha="center", fontsize=8)
    ax.set_ylim(0, 1.12); ax.set_xlabel("tick (0.5 s)"); ax.set_ylabel("P(person on path)")
    ax.set_title("Synthetic test episode (C = camera detection, ? = camera missing)")
    ax.legend(fontsize=7, loc="center right"); fig.tight_layout()
    fig.savefig(OUT / "example_episode.png", dpi=130); plt.close(fig)

    trace = s08_trace(expert)
    trace.to_csv(OUT / "s08_trace.csv", index=False)

    st, onset, blind, _ = tick_labels(test)
    md = [
        "# Extension: hidden Markov model for person presence",
        "",
        "**SYNTHETIC data** - 300 training and 200 test episodes from the warehouse simulator",
        f"({EPISODE_STATS['ticks']} ticks each; seeds 42 / 43). Test set: {int(st.sum())} person-present ticks,",
        f"{int(onset.sum())} onset ticks, {int(blind.sum())} ticks where a person stays on the path but the camera reports nothing.",
        "Expert parameters are assumptions EA-12/EA-13 (docs/assumptions.md).",
        "",
        "Online methods 'flag' a tick when the camera detects a person on the path (rule r3) or the",
        f"probability is >= the precaution threshold {POSSIBLE} (rules r7 / r59). Offline methods use 0.5.",
        "",
        md_table(df),
        "",
        "## Learned vs expert parameters",
        "",
        "| parameter | expert | supervised MLE | Baum-Welch (no labels) |",
        "|---|---|---|---|",
        f"| P(present -> present) | {expert.transition[1,1]:.3f} | {sup.transition[1,1]:.3f} | {bw.transition[1,1]:.3f} |",
        f"| P(absent -> present) | {expert.transition[0,1]:.3f} | {sup.transition[0,1]:.3f} | {bw.transition[0,1]:.3f} |",
        f"| P(camera detect / present) | {expert.camera[1,0]:.3f} | {sup.camera[1,0]:.3f} | {bw.camera[1,0]:.3f} |",
        f"| P(camera detect / absent) | {expert.camera[0,0]:.3f} | {sup.camera[0,0]:.3f} | {bw.camera[0,0]:.3f} |",
        f"| P(LiDAR return / present) | {expert.lidar[1,0]:.3f} | {sup.lidar[1,0]:.3f} | {bw.lidar[1,0]:.3f} |",
        f"| P(LiDAR return / absent) | {expert.lidar[0,0]:.3f} | {sup.lidar[0,0]:.3f} | {bw.lidar[0,0]:.3f} |",
        "",
        f"Baum-Welch converged in {len(ll_hist)} iterations (log-likelihood {ll_hist[0]:.1f} -> {ll_hist[-1]:.1f}).",
        "",
        "## S08 replay inside the integrated pipeline (expert parameters)",
        "",
        md_table(trace),
        "",
        "![example](example_episode.png)",
        "",
    ]
    (OUT / "hmm_report.md").write_text("\n".join(md), encoding="utf-8")
    print(df.to_string(index=False))
    print(trace.to_string(index=False))


if __name__ == "__main__":
    main()
