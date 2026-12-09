"""Phase 7 - PDDL planning tests."""

import re

import pytest

from robomind import config
from robomind.planning.planner import (PlanningState, battery_level, lower_map, plan_mission, plan_to_steps,
                                       validate)
from robomind.sim.scenario import load_all
from robomind.sim.simulator import Simulator
from robomind.sim.world import Warehouse

MISSION = [{"type": "deliver", "item": "tote_a3", "to": "PACK", "handover_to": "w_pack"}]


@pytest.fixture(scope="module")
def world():
    return Warehouse()


def state(world, **kw):
    base = dict(adjacency={k: sorted(v) for k, v in world.adjacency().items()}, mission=MISSION,
                items={k: v["zone"] for k, v in world.items.items()}, workers={"w_pack": "PACK"})
    return PlanningState(**{**base, **kw})


def test_domain_has_required_actions():
    text = (config.PLANNING_DIR / "domain.pddl").read_text()
    for action in ["move", "pick", "place", "charge", "wait", "hand-over"]:
        assert re.search(rf"\(:action {action}\b", text), action


def test_battery_discretisation():
    assert battery_level(10) == 0 and battery_level(19) == 1 and battery_level(100) == 18


@pytest.mark.parametrize("kw, status, must_contain", [
    (dict(robot_zone="C_MAIN", battery_pct=90), "ok", "hand-over"),
    (dict(robot_zone="DOCK", battery_pct=95, blocked=["X1"]), "rerouted", "c_top"),
    (dict(robot_zone="C_MAIN", battery_pct=19), "needs_charge", "charge"),
    (dict(robot_zone="C_MAIN", battery_pct=80, busy_junctions=["X1"]), "ok", "wait"),
])
def test_plan_status_and_validity(world, kw, status, must_contain):
    r = plan_mission(state(world, **kw))
    assert r.status == status
    assert any(must_contain in a for a in r.actions)
    assert validate(r.problem_file, r.actions)[0]
    if "blocked" in kw:
        assert not any(a.startswith("move") and a.split()[3] == "x1" for a in r.actions)


def test_removing_the_charger_makes_plan_impossible(world):
    with_charger = plan_mission(state(world, robot_zone="C_MAIN", battery_pct=19))
    without = plan_mission(state(world, robot_zone="C_MAIN", battery_pct=19, charger_ok=False))
    assert with_charger.status == "needs_charge" and without.status == "impossible"
    assert "charging station out of service" in without.reason


def test_validator_rejects_broken_plan(world):
    r = plan_mission(state(world, robot_zone="C_MAIN", battery_pct=19))
    broken = [a for a in r.actions if not a.startswith("charge")]
    ok, msg = validate(r.problem_file, broken)
    assert not ok and "not applicable" in msg


def test_one_gripper_forces_sequential_deliveries(world):
    two = MISSION + [{"type": "deliver", "item": "tote_a1", "to": "PACK", "handover_to": "w_pack"}]
    r = plan_mission(state(world, robot_zone="DOCK", battery_pct=95, mission=two))
    kinds = [a.split()[0] for a in r.actions if a.split()[0] in {"pick", "hand-over"}]
    assert kinds == ["pick", "hand-over", "pick", "hand-over"]


def test_plan_converts_to_drivable_simulator_steps(world):
    sc = {s.id: s for s in load_all()}["S04"]
    r = plan_mission(state(world, robot_zone="DOCK", battery_pct=95, blocked=["X1"]))
    steps = plan_to_steps(r.actions, world, lower_map(world.zones), "DOCK")
    sim = Simulator(sc, world)
    sim.set_plan(steps)  # raises if any goto has no cell path
    assert [s.kind for s in steps] == ["goto", "pick", "goto", "handover"]
    assert not any(world.zone_of(c) == "X1" for s in steps if s.kind == "goto" for c in s.cells)
