"""Phase 2 - simulator tests."""

import pytest

from robomind.sim.scenario import Scenario, load_all, validate
from robomind.sim.simulator import PlanStep, Simulator
from robomind.sim.world import Warehouse


@pytest.fixture(scope="module")
def world():
    return Warehouse()


@pytest.fixture(scope="module")
def scenarios():
    return {s.id: s for s in load_all()}


def test_zone_graph_is_connected_as_designed(world):
    adj = world.adjacency()
    assert adj["DOCK"] == {"C_MAIN"}
    assert adj["X1"] == {"C_MAIN", "C_EAST", "A3"}
    assert adj["PACK"] == {"WALK"}
    assert len(world.zones) == 11


def test_all_ten_scenarios_load_and_validate(scenarios):
    assert sorted(scenarios) == [f"S{i:02d}" for i in range(1, 11)]


def test_validation_rejects_actor_on_shelf(world, scenarios):
    bad = scenarios["S02"]
    broken = Scenario(**{**bad.__dict__, "actors": []})
    broken.actors = [type(bad.actors[0])("p", "Person", [(2, 4)])]  # (2,4) is a shelf cell
    with pytest.raises(ValueError, match="not free"):
        validate(broken, world)


def test_path_respects_zone_restriction_and_blocked_cells(world):
    full = world.path((2, 10), (14, 5))
    assert full and all(world.zone_of(c) != "C_TOP" for c in full)
    blocked = set(world.zones["X1"].cells)
    detour = world.path((2, 10), (14, 5), blocked=blocked)
    assert detour and not any(c in blocked for c in detour)
    assert len(detour) > len(full)


def test_same_seed_gives_identical_observations(scenarios):
    def run():
        sim = Simulator(scenarios["S08"], seed=7)
        sim.set_plan([PlanStep("goto", target=(14, 5))])
        out = []
        for _ in range(5):
            out.append(sim.observe().to_dict())
            sim.step(0.6)
        return out
    assert run() == run()


def test_lidar_dropout_reports_missing_not_clear(scenarios):
    sim = Simulator(scenarios["S06"])
    sim.set_plan([PlanStep("goto", target=(14, 5))])
    for _ in range(3):
        sim.step(1.2)
    obs = sim.observe()
    assert obs.lidar_status == "missing" and obs.lidar_path_obstacle_m is None


def test_lidar_misses_dark_clothing_but_ground_truth_has_person(scenarios):
    sim = Simulator(scenarios["S08"])
    sim.set_plan([PlanStep("goto", target=(14, 5))])
    obs, gt = sim.observe(), sim.ground_truth()
    assert obs.lidar_status == "ok" and obs.lidar_path_obstacle_m is None
    assert gt["person_in_path"]


def test_stop_means_no_motion_and_battery_drains_with_distance(scenarios):
    sim = Simulator(scenarios["S01"])
    sim.set_plan([PlanStep("goto", target=(14, 5))])
    start = sim.pos
    sim.step(0.0)
    assert sim.pos == start
    b0 = sim.battery
    sim.step(1.2)
    assert sim.pos != start and sim.battery < b0


def test_pick_and_handover_change_payload(scenarios, world):
    sim = Simulator(scenarios["S01"])
    sim.set_plan([PlanStep("goto", target=(14, 5)), PlanStep("pick", item="tote_a3")])
    for _ in range(40):
        sim.step(1.2)
    assert sim.holding == "tote_a3" and sim.payload == world.items["tote_a3"]["mass_kg"]


def test_charging_unavailable_is_logged(scenarios):
    sim = Simulator(scenarios["S09"])
    sim.set_plan([PlanStep("charge")])
    sim.step(0.0)
    assert sim.events[-1]["event"] == "charge_failed"
