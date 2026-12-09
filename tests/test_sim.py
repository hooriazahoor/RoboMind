"""Phase 2 - simulator tests (home world, scenarios, sensors)."""

import pytest

from robomind.sim.scenario import Scenario, load_all, validate
from robomind.sim.simulator import PlanStep, Simulator
from robomind.sim.world import Home


@pytest.fixture(scope="module")
def world():
    return Home()


@pytest.fixture(scope="module")
def scenarios():
    return {s.id: s for s in load_all()}


def test_zone_graph_is_connected_as_designed(world):
    adj = world.adjacency()
    assert adj["DOCK"] == {"HALL_W"}
    assert adj["J1"] == {"HALL_W", "HALL_E", "LIVING"}
    assert adj["D_BATH"] == {"HALL_E", "BATH"}
    assert adj["KITCHEN"] == {"HALL_W", "LIVING"}
    assert adj["STAIRS"] == {"HALL_W"}
    assert len(world.zones) == 11


def test_stair_landing_is_a_no_go_zone(world):
    assert world.nogo_zones == {"STAIRS"}
    stairs = set(world.zones["STAIRS"].cells)
    assert not stairs & set(world.free_cells())
    # even a path whose goal lies next to the stairs never enters them
    route = world.path((2, 5), (4, 6))
    assert route and not stairs & set(route)
    assert world.path((2, 5), (2, 8)) == []        # a goal on the landing is unreachable


def test_all_ten_scenarios_load_and_validate(scenarios):
    assert sorted(scenarios) == [f"S{i:02d}" for i in range(1, 11)]


def test_validation_rejects_actor_inside_a_wall(world, scenarios):
    bad = scenarios["S02"]
    broken = Scenario(**{**bad.__dict__, "actors": []})
    broken.actors = [type(bad.actors[0])("p", "Person", [(0, 0)])]  # (0,0) is a wall cell
    with pytest.raises(ValueError, match="not free"):
        validate(broken, world)


def test_path_respects_blocked_cells(world):
    full = world.path((2, 5), (17, 9))
    assert full and any(world.zone_of(c) == "J1" for c in full)
    blocked = set(world.zones["J1"].cells)
    detour = world.path((2, 5), (17, 9), blocked=blocked)
    assert detour and not any(c in blocked for c in detour)
    assert {"KITCHEN", "LIVING"} <= {world.zone_of(c) for c in detour}
    assert len(detour) > len(full)


def test_same_seed_gives_identical_observations(scenarios):
    def run():
        sim = Simulator(scenarios["S08"], seed=7)
        sim.set_plan([PlanStep("goto", target=(17, 9))])
        out = []
        for _ in range(5):
            out.append(sim.observe().to_dict())
            sim.step(0.4)
        return out
    assert run() == run()


def test_lidar_dropout_reports_missing_not_clear(scenarios):
    sim = Simulator(scenarios["S06"])
    sim.set_plan([PlanStep("goto", target=(17, 9))])
    for _ in range(3):
        sim.step(0.8)
    obs = sim.observe()
    assert obs.lidar_status == "missing" and obs.lidar_path_obstacle_m is None


def test_lidar_misses_crawling_child_but_ground_truth_has_person(scenarios):
    sim = Simulator(scenarios["S08"])
    sim.set_plan([PlanStep("goto", target=(17, 9))])
    obs, gt = sim.observe(), sim.ground_truth()
    assert obs.lidar_status == "ok" and obs.lidar_path_obstacle_m is None
    assert gt["person_in_path"]


def test_pet_tag_reports_distance_and_heading(scenarios):
    sim = Simulator(scenarios["S07"])
    sim.set_plan([PlanStep("goto", target=(17, 9))])
    sim.step(0.0)
    sim.step(0.0)
    obs, gt = sim.observe(), sim.ground_truth()
    assert obs.pet_tag_status == "ok" and obs.pet_m is not None and obs.pet_m <= 8.0
    assert obs.pet_next_zone == "J1"
    assert "pet_near" in gt


def test_stop_means_no_motion_and_battery_drains_with_distance(scenarios):
    sim = Simulator(scenarios["S01"])
    sim.set_plan([PlanStep("goto", target=(6, 2))])
    start = sim.pos
    sim.step(0.0)
    assert sim.pos == start
    b0 = sim.battery
    sim.step(0.8)
    assert sim.pos != start and sim.battery < b0


def test_pick_and_handover_change_payload(scenarios, world):
    sim = Simulator(scenarios["S01"])
    sim.set_plan([PlanStep("goto", target=(6, 2)), PlanStep("pick", item="mug_tea")])
    for _ in range(60):
        sim.step(0.8)
    assert sim.holding == "mug_tea" and sim.payload == world.items["mug_tea"]["mass_kg"]


def test_charging_unavailable_is_logged(scenarios):
    sim = Simulator(scenarios["S09"])
    sim.set_plan([PlanStep("charge")])
    sim.step(0.0)
    assert sim.events[-1]["event"] == "charge_failed"
