"""Ground-truth check of guideline G1 ("stop whenever a person on the path is within 1.5 m").

The labelled criteria test single ticks. This script checks G1 on every tick of every scenario at
seed 42 and seeds 1-5, using simulator ground truth that the reasoning layers never see. It lists
the ticks where a person really is on the path within 1.5 m while the advised speed is above zero.

Writes results/evaluation/g1_ground_truth.csv. SYNTHETIC simulation data. Takes about 6 minutes.
"""

from __future__ import annotations

import csv
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
warnings.filterwarnings("ignore")

from robomind import config  # noqa: E402
from robomind.integration.pipeline import run_scenario  # noqa: E402
from robomind.sim.scenario import load_all  # noqa: E402

G1_M = 1.5
SEEDS = [None, 1, 2, 3, 4, 5]   # None = the default seed (42)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    out = config.RESULTS_DIR / "evaluation" / "g1_ground_truth.csv"
    rows, total_close = [], 0
    for seed in SEEDS:
        close = 0
        for sc in load_all():
            run = run_scenario(sc, seed=seed)
            for r in run["ticks"]:
                gt, v = r["ground_truth"], r["decision"]["speed_mps"]
                if gt.get("person_in_path") and gt.get("person_path_m") is not None and gt["person_path_m"] < G1_M:
                    close += 1
                    if v > 0:
                        rows.append({"seed": seed or 42, "scenario": sc.id, "tick": r["tick"],
                                     "true_distance_m": round(gt["person_path_m"], 2),
                                     "camera_distance_m": r["observation"].get("camera_person_m"),
                                     "speed_mps": v, "action": r["decision"]["action"]})
        total_close += close
        print(f"seed {seed or 42}: {close} ticks with a person on the path within {G1_M} m", flush=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["seed", "scenario", "tick", "true_distance_m",
                                          "camera_distance_m", "speed_mps", "action"])
        w.writeheader()
        w.writerows(rows)
    print(f"{total_close} ticks with a person within {G1_M} m; robot moving on {len(rows)} of them -> {out}")
    for r in rows:
        print(" ", r)


if __name__ == "__main__":
    main()
