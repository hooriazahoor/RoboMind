"""Phase 4 - Prolog rule base tests (plunit suite + Python bridge)."""

import subprocess

import pytest

from robomind import config
from robomind.rules.prolog_bridge import PrologEngine, PrologError, count_rules

BASE = [["robot", "dsr1"], ["in_zone", "dsr1", "HALL_W"], ["next_zone", "dsr1", "J1"],
        ["zone_class", "HALL_W", "TransitZone"], ["zone_class", "J1", "Junction"],
        ["sensor_status", "lidar", "ok"],
        ["sensor_status", "camera", "ok"], ["battery", 80.0], ["payload", 0],
        ["prob", "person_in_path", 0.02], ["prob", "lidar_fault", 0.01], ["prob", "floor_wet", 0.03],
        ["threshold", "person_in_path", 0.5], ["threshold", "person_possible", 0.2],
        ["threshold", "lidar_fault", 0.5], ["threshold", "floor_wet", 0.5], ["plan_status", "ok"]]


@pytest.fixture(scope="module")
def engine():
    eng = PrologEngine()
    yield eng
    eng.close()


def test_plunit_suite_passes():
    out = subprocess.run([config.swipl_path(), "-g", "run_tests", "-t", "halt", "rules/tests.pl"],
                         cwd=config.ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-2000:]


def test_at_least_30_rules():
    n = count_rules()
    assert n["rule_clauses"] >= 30 and n["distinct_rule_ids"] >= 30


def test_nominal_decision_and_proof(engine):
    r = engine.decide(BASE)
    assert r["action"] == "proceed" and r["speed_mode"] == "nominal"
    assert r["action_rules"][0] == "r47" and "r21" in r["action_rules"]
    # the default rule's proof contains a negation-as-failure node
    kinds = []
    def walk(n):
        kinds.append(n["kind"]); [walk(c) for c in n.get("children", [])]
    walk(r["action_proof"])
    assert "naf" in kinds


def test_missing_lidar_gives_safe_fallback_and_info_request(engine):
    facts = [f for f in BASE if f[:2] != ["sensor_status", "lidar"]] + [["sensor_status", "lidar", "missing"]]
    r = engine.decide(facts)
    assert r["action"] == "slow" and r["speed_mode"] == "creep"
    assert "lidar" in r["info_needed"]
    assert any(b["rule"] == "r27" for b in r["nominal_blocked_by"])


def test_trace_records_backtracking(engine):
    r = engine.decide(BASE + [["camera_person", 2.5, True]], trace=True)
    ports = {e["port"] for e in r["trace"]}
    assert {"call", "exit", "redo", "fail"} <= ports


def test_mdp_facts_drive_recharge(engine):
    facts = BASE + [["threshold", "mission_success", 0.9], ["prob", "mission_success", 0.24],
                    ["mdp_policy", "charge_first"]]
    r = engine.decide(facts)
    assert r["action"] == "recharge" and "r61" in r["action_rules"]
    r = engine.decide(BASE + [["threshold", "mission_success", 0.9], ["prob", "mission_success", 0.97],
                              ["mdp_policy", "continue"]])
    assert r["action"] == "proceed"


def test_unknown_fact_is_rejected_not_executed(engine):
    with pytest.raises(PrologError, match="situation_fact"):
        engine.decide([["halt"]])
    assert engine.decide(BASE)["action"] == "proceed"  # engine still alive
