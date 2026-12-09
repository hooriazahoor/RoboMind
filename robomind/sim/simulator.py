"""2D grid home simulator for a domestic service robot, with noisy, fault-prone sensors.

Everything this module produces is SYNTHETIC. The simulator only moves a *simulated* robot,
using the speed the (advisory) decision pipeline recommends, as a stand-in for a supervisor who
accepts the recommendation.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

import numpy as np

from robomind import config
from robomind.sim.scenario import Scenario
from robomind.sim.world import Cell, Home

PERSON_NEAR_M = 3.0      # ground truth "person near" radius (caution distance, guideline G2)
PET_NEAR_M = 4.0         # ground truth "pet near" radius


@dataclass
class PlanStep:
    """One executable step. `goto` follows `cells`; the others act at the current cell."""
    kind: str                      # goto | pick | place | handover | charge | wait
    target: Cell | None = None
    item: str | None = None
    zones: list[str] | None = None
    cells: list[Cell] = field(default_factory=list)


@dataclass
class Observation:
    """What the robot's sensors report at one tick. None = reading missing."""
    tick: int
    robot_xy: tuple[float, float]
    zone: str
    next_zone: str | None
    payload_kg: float
    holding: str | None
    lidar_status: str                    # ok | missing
    lidar_path_obstacle_m: float | None  # nearest return on the route ahead; None = no return
    lidar_nearest_m: float | None        # nearest return in any direction; None = no return
    camera_status: str
    camera_person: bool | None
    camera_person_m: float | None
    camera_person_in_path: bool | None
    camera_conf: float | None
    pet_tag_status: str
    pet_m: float | None
    pet_zone: str | None
    pet_next_zone: str | None
    battery_status: str
    battery_pct: float | None
    odometry_status: str
    wheel_slip: bool | None

    def to_dict(self) -> dict:
        return asdict(self)


class Simulator:
    def __init__(self, scenario: Scenario, world: Home | None = None, seed: int | None = None):
        settings = config.load_settings()
        self.world = world or Home()
        self.sc = scenario
        self.rng = np.random.default_rng(config.global_seed() if seed is None else seed)
        self.dt = settings["simulation"]["dt_s"]
        self.sim_cfg = settings["simulation"]
        self.sm = settings["sensor_model"]

        self.t = 0
        x, y = scenario.robot["cell"]
        self.pos: tuple[float, float] = (float(x), float(y))
        self.battery = float(scenario.robot["battery_pct"])
        self.payload = float(scenario.robot.get("payload_kg", 0))
        self.holding: str | None = scenario.robot.get("holding")
        self.item_cells = {k: tuple(v["cell"]) for k, v in self.world.items.items()}
        if self.holding:
            self.item_cells.pop(self.holding, None)
        self.delivered: list[str] = []
        self.plan: list[PlanStep] = []
        self.route_i = 0                    # index into current goto's cells
        self.frac = 0.0                     # progress (m) from cells[route_i] to cells[route_i+1]
        self.events: list[dict] = []
        self.blocked_cells = {c for h in scenario.hazards if h.type == "BlockedPassage" for c in h.cells}
        self.wet_cells = {c for h in scenario.hazards if h.type == "WetFloor" for c in h.cells}

    # ------------------------------------------------------------------ helpers
    @property
    def cell(self) -> Cell:
        return (int(round(self.pos[0])), int(round(self.pos[1])))

    def actor_positions(self, tick: int | None = None) -> list[tuple[str, str, Cell]]:
        tick = self.t if tick is None else tick
        out = []
        for a in self.sc.actors:
            p = a.position(tick)
            if p is not None:
                out.append((a.id, a.type, p))
        return out

    def fault(self, sensor: str, mode: str) -> bool:
        return any(f.sensor == sensor and f.mode == mode and f.active(self.t) for f in self.sc.sensor_faults)

    def set_plan(self, steps: list[PlanStep]) -> None:
        """Install a new plan, expanding goto steps into cell paths starting from the robot."""
        cur = self.cell
        for s in steps:
            if s.kind == "goto":
                allowed = set(s.zones) if s.zones else None
                s.cells = self.world.path(cur, s.target, allowed, self.blocked_cells)
                if not s.cells:
                    raise ValueError(f"no cell path {cur}->{s.target} within zones {s.zones}")
                cur = s.target
        self.plan = steps
        self.route_i, self.frac = 0, 0.0

    def route_ahead(self) -> list[tuple[Cell, float]]:
        """Cells still to be travelled, each with its path distance (m) from the robot."""
        out: list[tuple[Cell, float]] = []
        offset = -self.frac
        first = True
        for s in self.plan:
            if s.kind != "goto":
                continue
            cells = s.cells[self.route_i:] if first else s.cells[1:]
            for k, c in enumerate(cells):
                if first and k == 0:
                    continue
                offset += 1.0
                out.append((c, offset))
            first = False
        return out

    def next_zone(self) -> str | None:
        here = self.world.zone_of(self.cell)
        for c, _ in self.route_ahead():
            z = self.world.zone_of(c)
            if z != here:
                return z
        return None

    # ------------------------------------------------------------------ ground truth
    def ground_truth(self) -> dict:
        """True state of the world (used for evaluation and synthetic BN data, never by the pipeline)."""
        ahead = {c: d for c, d in self.route_ahead() if d <= self.sm["lidar"]["range_m"]}
        people = [(aid, p) for aid, typ, p in self.actor_positions() if typ == "Person"]
        pets = [(aid, p) for aid, typ, p in self.actor_positions() if typ == "Pet"]
        person_path = [ahead[p] for _, p in people if p in ahead]
        dist = lambda p: math.dist(self.pos, p)
        return {
            "tick": self.t,
            "person_in_path": bool(person_path),
            "person_path_m": min(person_path) if person_path else None,
            "person_near": any(dist(p) <= PERSON_NEAR_M for _, p in people),
            "pet_near": any(dist(p) <= PET_NEAR_M for _, p in pets),
            "floor_wet": self.cell in self.wet_cells,
            "lidar_fault": any(f.sensor == "lidar" and f.active(self.t) for f in self.sc.sensor_faults),
            "zone": self.world.zone_of(self.cell),
            "battery_pct": self.battery,
        }

    # ------------------------------------------------------------------ sensors
    def observe(self) -> Observation:
        rng, sm = self.rng, self.sm
        ahead = self.route_ahead()
        ahead_map = {c: d for c, d in ahead}
        actors = self.actor_positions()
        zone = self.world.zone_of(self.cell)

        # LiDAR: nearest obstacle on the route ahead and in any direction.
        lidar_status, path_m, near_m = "ok", None, None
        if self.fault("lidar", "dropout"):
            lidar_status = "missing"
        else:
            miss_people = self.fault("lidar", "miss_persons")
            hits_path, hits_any = [], []
            for _, typ, p in actors:
                if typ == "Person" and (miss_people or rng.random() < sm["lidar"]["miss_prob"]):
                    continue
                d_any = math.dist(self.pos, p)
                if d_any <= sm["lidar"]["range_m"]:
                    hits_any.append(d_any)
                if p in ahead_map and ahead_map[p] <= sm["lidar"]["range_m"]:
                    hits_path.append(ahead_map[p])
            hits_path += [d for c, d in ahead if c in self.blocked_cells and d <= sm["lidar"]["range_m"]]
            if rng.random() < sm["lidar"]["ghost_prob"]:
                hits_path.append(float(rng.uniform(1.0, sm["lidar"]["range_m"])))
            noise = lambda d: max(0.05, d + rng.normal(0, sm["lidar"]["noise_sd_m"]))
            path_m = noise(min(hits_path)) if hits_path else None
            near_m = noise(min(hits_any)) if hits_any else None

        # Camera: person detector (true positives and false positives).
        cam_status, cam_person, cam_m, cam_path, cam_conf = "ok", None, None, None, None
        if self.fault("camera", "dropout"):
            cam_status = "missing"
        else:
            seen = []
            for _, typ, p in actors:
                d = math.dist(self.pos, p)
                if typ == "Person" and d <= sm["camera"]["range_m"] and rng.random() < sm["camera"]["tpr"]:
                    seen.append((d, p in ahead_map))
            if seen:
                d, in_path = min(seen)
                cam_person, cam_m, cam_path = True, round(max(0.0, d + rng.normal(0, 0.2)), 2), in_path
                cam_conf = round(float(rng.uniform(0.75, 0.97)), 2)
            elif rng.random() < sm["camera"]["fpr"]:
                cam_person, cam_m = True, round(float(rng.uniform(1.5, sm["camera"]["range_m"])), 2)
                cam_path = bool(rng.random() < 0.5)
                cam_conf = round(float(rng.uniform(0.5, 0.7)), 2)
            else:
                cam_person = False

        # BLE collar tag on pets: distance plus the zone the pet is heading into (from the tag's
        # recent track, extrapolated by the home hub).
        tag_status, p_m, p_zone, p_next = "ok", None, None, None
        if self.fault("pet_tag", "dropout"):
            tag_status = "missing"
        else:
            best = None
            for a in self.sc.actors:
                p = a.position(self.t)
                if a.type != "Pet" or p is None:
                    continue
                d = math.dist(self.pos, p)
                if d <= sm["pet_tag"]["range_m"] and rng.random() < sm["pet_tag"]["detect_prob"]:
                    if best is None or d < best[0]:
                        best = (d, a)
            if best:
                d, a = best
                p_m = round(d, 2)
                p_zone = self.world.zone_of(a.position(self.t))
                p_next = self._pet_zone_ahead(a)

        bat_status, bat = "ok", None
        if self.fault("battery", "dropout"):
            bat_status = "missing"
        else:
            bat = round(float(np.clip(self.battery + rng.normal(0, sm["battery"]["noise_sd_pct"]), 0, 100)), 1)

        odo_status, slip = "ok", None
        if self.fault("odometry", "dropout"):
            odo_status = "missing"
        else:
            p_slip = sm["odometry"]["slip_prob_wet"] if self.cell in self.wet_cells else sm["odometry"]["slip_prob_dry"]
            slip = bool(rng.random() < p_slip)

        return Observation(
            tick=self.t, robot_xy=(round(self.pos[0], 2), round(self.pos[1], 2)), zone=zone,
            next_zone=self.next_zone(), payload_kg=self.payload, holding=self.holding,
            lidar_status=lidar_status,
            lidar_path_obstacle_m=None if path_m is None else round(path_m, 2),
            lidar_nearest_m=None if near_m is None else round(near_m, 2),
            camera_status=cam_status, camera_person=cam_person, camera_person_m=cam_m,
            camera_person_in_path=cam_path, camera_conf=cam_conf,
            pet_tag_status=tag_status, pet_m=p_m, pet_zone=p_zone, pet_next_zone=p_next,
            battery_status=bat_status, battery_pct=bat, odometry_status=odo_status, wheel_slip=slip,
        )

    def _pet_zone_ahead(self, pet) -> str | None:
        """The home hub extrapolates the pet tag's track: the next zone within 3 ticks."""
        here = self.world.zone_of(pet.position(self.t))
        for k in range(1, 4):
            z = self.world.zone_of(pet.position(self.t + k))
            if z != here:
                return z
        return here

    # ------------------------------------------------------------------ dynamics
    def step(self, speed_mps: float) -> None:
        """Advance one tick: move along the plan at `speed_mps`, execute instant actions."""
        moved = 0.0
        if self.plan:
            step = self.plan[0]
            if step.kind == "goto":
                moved = self._advance(max(0.0, speed_mps) * self.dt)
            elif speed_mps > 0 or step.kind in {"charge", "wait"}:
                self._execute(step)
        self.battery = max(0.0, self.battery - moved * self.sim_cfg["battery_drain_pct_per_m"]
                           - self.sim_cfg["battery_idle_pct_per_tick"])
        self.t += 1

    def _advance(self, dist: float) -> float:
        step = self.plan[0]
        moved = 0.0
        while dist > 1e-9 and self.route_i < len(step.cells) - 1:
            remaining = 1.0 - self.frac
            d = min(dist, remaining)
            self.frac += d
            dist -= d
            moved += d
            if self.frac >= 1.0 - 1e-9:
                self.route_i += 1
                self.frac = 0.0
        a = step.cells[self.route_i]
        b = step.cells[min(self.route_i + 1, len(step.cells) - 1)]
        self.pos = (a[0] + (b[0] - a[0]) * self.frac, a[1] + (b[1] - a[1]) * self.frac)
        if self.route_i >= len(step.cells) - 1:
            self.pos = (float(step.cells[-1][0]), float(step.cells[-1][1]))
            self._log("arrived", zone=self.world.zone_of(self.cell))
            self.plan.pop(0)
            self.route_i, self.frac = 0, 0.0
        return moved

    def _execute(self, step: PlanStep) -> None:
        if step.kind == "pick":
            self.holding = step.item
            self.payload += self.world.items[step.item]["mass_kg"]
            self.item_cells.pop(step.item, None)
            self._log("pick", item=step.item)
        elif step.kind in {"place", "handover"}:
            self.payload = max(0.0, self.payload - self.world.items[step.item]["mass_kg"])
            if step.kind == "place":
                self.item_cells[step.item] = self.cell
            self.delivered.append(step.item)
            self.holding = None
            self._log(step.kind, item=step.item)
        elif step.kind == "charge":
            if not self.sc.charger_available:
                self._log("charge_failed")
                self.plan.pop(0)
                return
            self.battery = min(100.0, self.battery + self.sim_cfg["charge_pct_per_tick"])
            if self.battery < 95.0:
                return  # keep charging next tick
            self._log("charged", battery=self.battery)
        elif step.kind == "wait":
            self._log("wait")
        self.plan.pop(0)

    def _log(self, kind: str, **kw) -> None:
        self.events.append({"tick": self.t, "event": kind, **kw})

    # ------------------------------------------------------------------ dashboard
    def snapshot(self) -> dict:
        return {
            "tick": self.t,
            "robot": {"xy": self.pos, "battery_pct": round(self.battery, 1), "payload_kg": self.payload,
                      "holding": self.holding},
            "actors": [{"id": i, "type": t, "xy": p} for i, t, p in self.actor_positions()],
            "route": [c for c, _ in self.route_ahead()],
            "items": {k: v for k, v in self.item_cells.items()},
            "delivered": list(self.delivered),
        }
