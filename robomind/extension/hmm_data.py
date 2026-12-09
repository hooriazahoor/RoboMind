"""SYNTHETIC labelled episodes for the person-presence HMM, logged from the real simulator.

Each episode: the robot drives a random route at a constant 0.8 m/s for T ticks. With probability
EPISODE_STATS['person'] a worker steps from a cell beside the route onto the route, stays for a
random time, and steps back. LiDAR 'miss_persons' faults and camera dropouts are injected at random.
Ground truth state per tick = a person is on the route within 8 m (simulator ground truth).
The sensor readings come from the simulator's sensor models (config/settings.yaml, SYNTHETIC).
"""

from __future__ import annotations

import numpy as np

from robomind import config
from robomind.extension.hmm import RANGE_M, encode
from robomind.sim.scenario import Actor, Scenario, SensorFault
from robomind.sim.simulator import PlanStep, Simulator
from robomind.sim.world import Warehouse

EPISODE_STATS = {
    "ticks": 24,
    "speed_mps": 0.8,
    "person": 0.7,               # P(a worker crosses onto the route during the episode)
    "enter_tick": (0, 14),       # uniform range
    "stay_ticks": (2, 12),
    "lidar_miss_persons": 0.2,   # P(LiDAR blind to people for the whole episode)
    "camera_dropout": 0.15,      # P(a 2-5 tick camera dropout)
}


def generate_episodes(n: int, seed: int | None = None) -> list[dict]:
    seed = config.global_seed() if seed is None else seed
    rng = np.random.default_rng(seed)
    world = Warehouse()
    free = list(world.cell_zone)
    st = EPISODE_STATS
    T = st["ticks"]
    episodes = []
    while len(episodes) < n:
        start, goal = free[rng.integers(len(free))], free[rng.integers(len(free))]
        route = world.path(start, goal)
        if len(route) < 25:
            continue
        actors = []
        if rng.random() < st["person"]:
            k = int(rng.integers(4, 16))
            side = [c for c in world.neighbours(route[k]) if c not in route]
            if side:
                off = side[rng.integers(len(side))]
                a = int(rng.integers(*st["enter_tick"]))
                b = int(rng.integers(*st["stay_ticks"]))
                actors.append(Actor("p", "Person", [off] * a + [route[k]] * b + [off] * T))
        faults = []
        if rng.random() < st["lidar_miss_persons"]:
            faults.append(SensorFault("lidar", "miss_persons"))
        if rng.random() < st["camera_dropout"]:
            f0 = int(rng.integers(0, T - 5))
            faults.append(SensorFault("camera", "dropout", f0, f0 + int(rng.integers(1, 5))))
        sc = Scenario("HMM", "generated", "", {"cell": list(start), "battery_pct": 90}, [], T, [],
                      actors=actors, sensor_faults=faults)
        sim = Simulator(sc, world, seed=int(rng.integers(2**31)))
        sim.set_plan([PlanStep("goto", target=goal)])
        obs, states = [], []
        for _ in range(T):
            o, gt = sim.observe().to_dict(), sim.ground_truth()
            present = gt["person_in_path"] and gt["person_path_m"] is not None and gt["person_path_m"] <= RANGE_M
            obs.append(encode(o))
            states.append("present" if present else "absent")
            sim.step(st["speed_mps"])
        episodes.append({"obs": obs, "states": states,
                         "faults": [f"{f.sensor}:{f.mode}" for f in faults]})
    return episodes
