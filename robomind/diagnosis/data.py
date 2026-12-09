"""SYNTHETIC training data for Bayesian-network parameter learning.

Each row is one simulator tick in a randomly generated situation: the hidden ground truth
(person in path, pet near, wet floor, LiDAR fault) is sampled from SITE_STATISTICS, the
situation is placed into the real home simulator, and the simulator's sensor models produce
the observations. The data is therefore "logged" from the simulator, not from the BN itself.

SITE_STATISTICS are the synthetic household's true frequencies; they deliberately differ from
the expert assumptions in bn_model.py so that learning has something to discover.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from robomind import config
from robomind.diagnosis.bn_model import PET_NEAR_M
from robomind.sim.scenario import Actor, Hazard, Scenario, SensorFault
from robomind.sim.simulator import PlanStep, Simulator
from robomind.sim.world import Home

SITE_STATISTICS = {
    "person_in_path": {"activity": 0.30, "transit": 0.06},
    "person_elsewhere": 0.30,          # person nearby but not on the route
    "pet_near": {"activity": 0.12, "transit": 0.18},
    "floor_wet": 0.06,
    "wet_reported": 0.55,              # P(report | wet)
    "false_wet_report": 0.02,          # P(report | dry)
    "lidar_fault": 0.04,               # LiDAR misses people (low-reflectivity / scan-plane fault)
}

COLUMNS = ["ZoneActivity", "PersonInPath", "PetNear", "LidarFault", "FloorWet", "CameraPerson",
           "LidarObstacle", "PetTag", "WetReport", "WheelSlip", "CollisionRisk"]


def _yn(b: bool) -> str:
    return "yes" if b else "no"


def collision_risk_label(gt: dict, pet_d: float | None) -> str:
    """Synthetic ground-truth risk rule used to label rows (documented, deterministic)."""
    close_person = gt["person_in_path"] and gt["person_path_m"] is not None and gt["person_path_m"] <= 3.0
    close_pet = pet_d is not None and pet_d <= 1.5
    if close_person or (gt["person_in_path"] and gt["floor_wet"]):
        return "high"
    if gt["person_in_path"] or gt["pet_near"] or gt["floor_wet"] or close_pet:
        return "medium"
    return "low"


def generate(n: int, seed: int | None = None) -> pd.DataFrame:
    seed = config.global_seed() if seed is None else seed
    rng = np.random.default_rng(seed)
    world = Home()
    free = world.free_cells()
    st = SITE_STATISTICS
    rows = []
    while len(rows) < n:
        start = free[rng.integers(len(free))]
        goal = free[rng.integers(len(free))]
        route = world.path(start, goal)
        if len(route) < 10:
            continue
        zone = world.zones[world.zone_of(start)]
        activity = "activity" if zone.resident_activity else "transit"

        actors = []
        if rng.random() < st["person_in_path"][activity]:
            k = int(rng.integers(1, min(9, len(route))))
            actors.append(Actor("p", "Person", [route[k]]))
        elif rng.random() < st["person_elsewhere"]:
            off = [c for c in free if c not in route and np.hypot(c[0] - start[0], c[1] - start[1]) <= 6]
            if off:
                actors.append(Actor("p", "Person", [off[rng.integers(len(off))]]))
        if rng.random() < st["pet_near"][activity]:
            near = [c for c in free if 1 <= np.hypot(c[0] - start[0], c[1] - start[1]) <= PET_NEAR_M]
            actors.append(Actor("pet", "Pet", [near[rng.integers(len(near))]]))
        wet = rng.random() < st["floor_wet"]
        hazards = [Hazard("WetFloor", zone.id, [start])] if wet else []
        reported = rng.random() < (st["wet_reported"] if wet else st["false_wet_report"])
        faults = [SensorFault("lidar", "miss_persons")] if rng.random() < st["lidar_fault"] else []

        sc = Scenario("GEN", "generated", "", {"cell": list(start), "battery_pct": 80}, [], 1, [],
                      actors=actors, hazards=hazards, sensor_faults=faults)
        sim = Simulator(sc, world, seed=int(rng.integers(2**31)))
        sim.set_plan([PlanStep("goto", target=goal)])
        obs, gt = sim.observe(), sim.ground_truth()
        rows.append({
            "ZoneActivity": activity,
            "PersonInPath": _yn(gt["person_in_path"]),
            "PetNear": _yn(gt["pet_near"]),
            "LidarFault": _yn(bool(faults)),
            "FloorWet": _yn(gt["floor_wet"]),
            "CameraPerson": _yn(bool(obs.camera_person and obs.camera_person_in_path)),
            "LidarObstacle": _yn(obs.lidar_path_obstacle_m is not None),
            "PetTag": _yn(obs.pet_m is not None and obs.pet_m <= PET_NEAR_M),
            "WetReport": _yn(reported),
            "WheelSlip": _yn(bool(obs.wheel_slip)),
            "CollisionRisk": collision_risk_label(gt, obs.pet_m),
        })
    return pd.DataFrame(rows, columns=COLUMNS)


def dataset_path(n: int) -> str:
    return str(config.DATA_DIR / "synthetic" / f"bn_training_logs_SYNTHETIC_n{n}_seed{config.global_seed()}.csv")
