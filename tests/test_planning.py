"""Phase 7 - PDDL planning tests."""

import re

import pytest

from robomind import config
from robomind.planning.planner import (MAX_LEVEL, PlanningState, battery_level, lower_map, plan_mission,
                                       plan_signature, plan_to_steps, validate, validate_result)
from robomind.sim.scenario import load_all
from robomind.sim.simulator import Simulator
from robomind.sim.world import Home

MISSION = [{"type": "deliver", "item": "medicine_box", "to": "LIVING", "handover_to": "res_alice"}]


@pytest.fixture(scope="module")
def world():
    return Home()


def state(world, **kw):
    base = dict(adjacency={k: sorted(v) for k, v in world.adjacency().items()}, mission=MISSION,
                items={k: v["zone"] for k, v in world.items.items()},
                residents={k: v["zone"] for k, v in world.residents.items()}, nogo=sorted(world.nogo_zones))
    return PlanningState(**{**base, **kw})


def moves_into(actions, zone):
    return [a for a in actions if a.startswith("move") and a.split()[3] == zone.lower()]


def test_domain_has_required_actions():
    text = (config.PLANNING_DIR / "domain.pddl").read_text()
    assert "(define (domain domestic-service-robot)" in text
    for action in ["move", "pick", "place", "charge", "wait", "hand-over"]:
        assert re.search(rf"\(:action {action}\b", text), action


def test_battery_discretisation():
    assert battery_level(10) == 0 and battery_level(19) == 3 and battery_level(32) == 7
    assert battery_level(100) == MAX_LEVEL == 30


@pytest.mark.parametrize("kw, status, must_contain", [
    (dict(robot_zone="HALL_E", battery_pct=85), "ok", "hand-over"),
    (dict(robot_zone="DOCK", battery_pct=95, blocked=["J1"]), "rerouted", "kitchen"),
    (dict(robot_zone="HALL_W", battery_pct=19), "needs_charge", "charge"),
    (dict(robot_zone="HALL_W", battery_pct=32, busy_junctions=["J1"]), "ok", "wait"),
    (dict(robot_zone="HALL_W", battery_pct=32, charge_first=True), "charge_first", "charge"),
])
def test_plan_status_and_validity(world, kw, status, must_contain):
    r = plan_mission(state(world, **kw))
    assert r.status == status
    assert any(must_contain in a for a in r.actions)
    assert validate_result(r)[0]
    if "blocked" in kw:
        assert not moves_into(r.actions, "J1")


def test_planner_never_enters_the_stair_landing(world):
    # STAIRS is a NoGoZone (DropOff hazard): even a mission whose shortest path would not need it
    # must never contain a move into it, and the zone has no (clear) fact.
    from robomind.planning.planner import to_problem
    s = state(world, robot_zone="HALL_W", battery_pct=90)
    assert "(clear STAIRS)" not in to_problem(s) and "(clear HALL_W)" in to_problem(s)
    assert not moves_into(plan_mission(s).actions, "STAIRS")


def test_marginal_battery_plan_fits_exactly_without_mdp_advice(world):
    """S05: the deterministic plan uses all 7 levels - it has no slack for a single detour."""
    r = plan_mission(state(world, robot_zone="HALL_W", battery_pct=32))
    assert r.status == "ok" and r.actions[-2].endswith("b0") and len(moves_into(r.actions, "BATH")) == 1


def test_charge_first_charges_before_any_pick(world):
    r = plan_mission(state(world, robot_zone="HALL_W", battery_pct=32, charge_first=True))
    kinds = [a.split()[0] for a in r.actions]
    assert kinds.index("charge") < kinds.index("pick") and len(r.segments) == 2


def test_charge_first_is_part_of_the_replanning_signature(world):
    a = state(world, robot_zone="HALL_W", battery_pct=32)
    b = state(world, robot_zone="HALL_W", battery_pct=32, charge_first=True)
    assert plan_signature(a) != plan_signature(b)


def test_removing_the_charger_makes_plan_impossible(world):
    with_charger = plan_mission(state(world, robot_zone="HALL_W", battery_pct=19))
    without = plan_mission(state(world, robot_zone="HALL_W", battery_pct=19, charger_ok=False))
    assert with_charger.status == "needs_charge" and without.status == "impossible"
    assert "charging station out of service" in without.reason


def test_validator_rejects_broken_plan(world):
    r = plan_mission(state(world, robot_zone="HALL_W", battery_pct=19))
    broken = [a for a in r.actions if not a.startswith("charge")]
    ok, msg = validate(r.problem_file, broken)
    assert not ok and "not applicable" in msg


def test_one_gripper_forces_sequential_deliveries(world):
    two = MISSION + [{"type": "deliver", "item": "mug_tea", "to": "LIVING", "handover_to": "res_alice"}]
    r = plan_mission(state(world, robot_zone="DOCK", battery_pct=95, mission=two))
    kinds = [a.split()[0] for a in r.actions if a.split()[0] in {"pick", "hand-over"}]
    assert kinds == ["pick", "hand-over", "pick", "hand-over"]


def test_plan_converts_to_drivable_simulator_steps(world):
    sc = {s.id: s for s in load_all()}["S04"]
    r = plan_mission(state(world, robot_zone="DOCK", battery_pct=95, blocked=["J1"]))
    steps = plan_to_steps(r.actions, world, lower_map(world.zones), "DOCK")
    sim = Simulator(sc, world)
    sim.set_plan(steps)  # raises if any goto has no cell path
    assert [s.kind for s in steps] == ["goto", "pick", "goto", "handover"]
    assert not any(world.zone_of(c) == "J1" for s in steps if s.kind == "goto" for c in s.cells)
