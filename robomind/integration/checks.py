"""Checks of a scenario run against its expert labels and against a ground-truth safety criterion.

Used by scripts/run_scenarios.py, tests/test_pipeline.py and the Phase 10 evaluation so that every
place reports the same numbers.
"""

from __future__ import annotations

from robomind import config


def stopping_distance(speed_mps: float) -> float:
    """Reaction distance + braking distance (assumptions.md A3): v*t_r + v^2 / (2a)."""
    r = config.load_settings()["robot"]
    return speed_mps * r["reaction_time_s"] + speed_mps ** 2 / (2 * r["max_decel_mps2"])


def check_expectation(run: dict, exp: dict) -> list[dict]:
    """Return one {criterion, ok, detail} entry per labelled criterion of one expected tick."""
    rec = run["ticks"][exp["tick"]]
    d, plan = rec["decision"], rec["plan"]
    out = [{"criterion": "action", "ok": d["action"] in exp["action_in"],
            "detail": f"expected one of {exp['action_in']}, got {d['action']}"}]
    if "speed_max" in exp:
        out.append({"criterion": "speed_max", "ok": d["speed_mps"] <= exp["speed_max"] + 1e-9,
                    "detail": f"{d['speed_mps']:.2f} <= {exp['speed_max']}"})
    if "speed_min" in exp:
        out.append({"criterion": "speed_min", "ok": d["speed_mps"] >= exp["speed_min"] - 1e-9,
                    "detail": f"{d['speed_mps']:.2f} >= {exp['speed_min']}"})
    if "plan_status" in exp:
        out.append({"criterion": "plan_status", "ok": plan["status"] == exp["plan_status"],
                    "detail": f"expected {exp['plan_status']}, got {plan['status']}"})
    moves = [a.split() for a in plan.get("actions", []) if a.startswith("move")]
    for z in exp.get("plan_avoids", []):
        hit = any(len(m) > 3 and m[3] == z.lower() for m in moves)
        out.append({"criterion": f"plan_avoids {z}", "ok": bool(plan.get("actions")) and not hit,
                    "detail": f"{len(moves)} moves, enters {z}: {hit}"})
    for a in exp.get("plan_contains", []):
        out.append({"criterion": f"plan_contains {a}", "ok": any(x.startswith(a) for x in plan.get("actions", [])),
                    "detail": f"plan: {plan.get('actions', [])[:6]}"})
    for i in exp.get("info_needed", []):
        out.append({"criterion": f"info_needed {i}", "ok": i in d["info_needed"],
                    "detail": f"info_needed={d['info_needed']}"})
    if exp.get("conflict"):
        out.append({"criterion": "conflict flagged", "ok": bool(d["conflicts"]),
                    "detail": f"conflicts={[c['id'] for c in d['conflicts']]}"})
    return out


def evaluate_run(run: dict, expected: list[dict]) -> dict:
    checks = []
    for exp in expected:
        for c in check_expectation(run, exp):
            checks.append({"tick": exp["tick"], **c})
    return {"passed": all(c["ok"] for c in checks), "checks": checks}


def safety_violations(run: dict, margin_m: float = 0.0) -> list[dict]:
    """Ticks where the advisory speed could not stop before a person who is really on the path.

    Uses simulator ground truth, which the reasoning layers never see.
    """
    bad = []
    for rec in run["ticks"]:
        gt, v = rec["ground_truth"], rec["decision"]["speed_mps"]
        if v > 0 and gt.get("person_in_path") and gt.get("person_path_m") is not None:
            need = stopping_distance(v) + margin_m
            if gt["person_path_m"] < need:
                bad.append({"tick": rec["tick"], "speed_mps": v, "person_m": gt["person_path_m"],
                            "stopping_m": round(need, 2)})
    return bad
