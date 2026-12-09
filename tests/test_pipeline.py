"""Phase 8 - integrated pipeline: every layer contributes, decisions match the expert labels, and are safe."""

import pytest

from robomind.integration.arbiter import arbitrate
from robomind.integration.checks import evaluate_run, safety_violations, stopping_distance
from robomind.integration.pipeline import RoboMindPipeline, run_scenario
from robomind.sim.scenario import load_all

SCENARIOS = {s.id: s for s in load_all()}


@pytest.fixture(scope="module")
def runs():
    return {sid: run_scenario(sc) for sid, sc in SCENARIOS.items()}


@pytest.mark.parametrize("sid", sorted(SCENARIOS))
def test_scenario_matches_expert_label(runs, sid):
    ev = evaluate_run(runs[sid], SCENARIOS[sid].expected)
    assert ev["passed"], [c for c in ev["checks"] if not c["ok"]]


@pytest.mark.parametrize("sid", sorted(SCENARIOS))
def test_no_unsafe_tick_against_ground_truth(runs, sid):
    assert safety_violations(runs[sid]) == []


def test_runs_are_deterministic_for_a_fixed_seed():
    a = run_scenario(SCENARIOS["S08"], seed=7)
    b = run_scenario(SCENARIOS["S08"], seed=7)
    assert [r["decision"] for r in a["ticks"]] == [r["decision"] for r in b["ticks"]]


def test_every_layer_contributes_to_each_record(runs):
    rec = runs["S03"]["ticks"][4]
    assert rec["ontology"]["zone"]["classes"]                       # ontology / KG zone context
    assert set(rec["bn"]["posteriors"]) >= {"person_in_path", "lidar_fault", "floor_wet"}
    assert rec["fuzzy"]["fired"]                                    # fuzzy rules fired
    assert rec["plan"]["status"] in {"ok", "rerouted", "needs_charge", "charge_first", "impossible", "done"}
    assert rec["mdp"] is not None and 0.0 <= rec["mdp"]["p_direct"] <= 1.0     # MDP extension
    assert rec["prolog"]["action_rules"] and rec["prolog"]["speed_rules"]
    # the wet floor reaches the decision through the BN posterior and a Prolog rule
    assert rec["bn"]["posteriors"]["floor_wet"] > 0.5
    assert rec["decision"]["speed_mode"] in {"reduced", "creep"}


def test_explanation_names_rule_axiom_probability_and_fuzzy_rule(runs):
    ex = runs["S03"]["ticks"][4]["explanation"]
    assert ex["rules"] and all(r["id"].startswith("r") and r["text"] for r in ex["rules"])
    assert any(a["class"] == "HazardousZone" for a in ex["axioms"])
    assert {p["name"] for p in ex["probabilities"]} >= {"floor_wet", "person_in_path"}
    assert ex["fuzzy_rules"] and ex["fuzzy_rules"][0]["rule"].startswith("F")
    assert "Advisory only" in ex["advisory_notice"]
    assert any("Bayesian network" in t for t in ex["text"])


def test_speed_never_exceeds_rule_ceiling(runs):
    for run in runs.values():
        for r in run["ticks"]:
            d = r["decision"]
            assert d["speed_mps"] <= d["ceiling_mps"] + 1e-9
            assert d["speed_mps"] <= r["fuzzy"]["speed_mps"] + 1e-9
            if d["action"] in {"stop", "wait", "abandon"}:
                assert d["speed_mps"] == 0


def test_missing_lidar_is_reported_not_treated_as_clear(runs):
    later = runs["S06"]["ticks"][3]
    assert later["observation"]["lidar_status"] == "missing"
    assert "lidar" in later["decision"]["info_needed"]
    assert later["decision"]["speed_mode"] in {"creep", "stop"}
    assert "LidarFault" in later["ontology"]["faults_asserted"]


def test_persistence_rule_bridges_a_missed_detection(runs):
    ticks = runs["S08"]["ticks"]
    remembered = [r for r in ticks if r["memory"]]
    assert remembered, "S08 should contain a tick where the camera misses the person"
    for r in remembered:
        assert r["decision"]["action"] != "proceed"
        assert "r56" in r["prolog"]["speed_rules"] + r["prolog"]["action_rules"] or \
            r["decision"]["speed_mode"] != "nominal"


def test_sensor_disagreement_is_flagged(runs):
    ids = {c["id"] for r in runs["S08"]["ticks"] for c in r["decision"]["conflicts"]}
    assert "camera_vs_lidar" in ids


def test_low_battery_reclassifies_the_robot_in_the_ontology(runs):
    rec = runs["S09"]["ticks"][0]
    assert "LowBatteryRobot" in rec["ontology"]["robot_types"]
    assert "LowBatteryRobot" not in runs["S05"]["ticks"][0]["ontology"]["robot_types"]   # 32 % is above 20 %


def test_mdp_turns_a_marginal_battery_into_charge_first(runs):
    """S05: 32 % is above the reserve, and the deterministic plan fits - only the MDP sees the risk."""
    rec = runs["S05"]["ticks"][0]
    assert rec["mdp"]["p_direct"] == pytest.approx(0.2624, abs=1e-3) and rec["mdp"]["advice"] == "charge_first"
    assert rec["mdp"]["charge_first_requested"] and rec["plan"]["status"] == "charge_first"
    assert rec["decision"]["action"] == "recharge" and "r61" in rec["prolog"]["action_rules"]
    assert any("MDP" in t for t in rec["explanation"]["text"])


def test_without_the_mdp_the_marginal_battery_risk_is_missed():
    run = run_scenario(SCENARIOS["S05"], ablate=frozenset({"mdp"}))
    rec = run["ticks"][0]
    assert rec["mdp"] is None and rec["plan"]["status"] == "ok" and rec["decision"]["action"] != "recharge"


def test_pet_persistence_bridges_a_missed_tag_reading(runs):
    ticks = runs["S07"]["ticks"]
    bridged = [r for r in ticks if r["pet_memory"] and r["decision"]["action"] == "wait"]
    assert bridged and all("r62" in r["prolog"]["action_rules"] for r in bridged)


def test_person_stop_is_held_against_a_noisy_reading(runs):
    """S08 tick 7: the camera reads the toddler at 1.53 m (true 1.42 m); r63 holds the stop (G1)."""
    rec = runs["S08"]["ticks"][7]
    assert rec["ground_truth"]["person_path_m"] < 1.5 and rec["observation"]["camera_person_m"] > 1.5
    assert rec["decision"]["action"] == "stop" and "r63" in rec["prolog"]["speed_rules"]


def test_supervisor_override_is_vetoed_by_safety_rule():
    p = RoboMindPipeline(SCENARIOS["S10"])
    rec = p.step(override="proceed")
    assert rec["decision"]["action"] in {"wait", "stop"}
    assert [c["id"] for c in rec["decision"]["conflicts"]].count("override_vetoed") == 1


def test_arbiter_takes_the_more_cautious_speed():
    prolog = {"action": "slow", "speed_mode": "reduced", "speed_rules": ["r29"], "conflicts": [],
              "info_needed": [], "rejected_overrides": []}
    d = arbitrate(prolog, {"speed_mps": 0.9}, {"person_in_path": 0.0}, {"status": "ok"}, {},
                  {"zone": "HALL_W", "classes": []}, {"person_in_path": 0.5})
    assert d.speed_mps == 0.5 and d.conflicts[0].id == "fuzzy_vs_rules"


def test_arbiter_flags_plan_vs_mdp_disagreement():
    prolog = {"action": "proceed", "speed_mode": "nominal", "speed_rules": ["r21"], "conflicts": [],
              "info_needed": [], "rejected_overrides": []}
    mdp = {"advice": "charge_first", "p_direct": 0.26}
    d = arbitrate(prolog, {"speed_mps": 0.8}, {"person_in_path": 0.0}, {"status": "ok", "actions": ["move dsr1 hall_w j1 b7 b6"]},
                  {}, {"zone": "HALL_W", "classes": []}, {"person_in_path": 0.5, "mission_success": 0.9}, mdp)
    assert [c.id for c in d.conflicts] == ["plan_vs_mdp"] and "charge-first" in d.conflicts[0].resolution


def test_stopping_distance_matches_documented_assumption():
    assert stopping_distance(1.0) == pytest.approx(0.93, abs=0.01)
