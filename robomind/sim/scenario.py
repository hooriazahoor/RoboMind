"""Scenario files (scenarios/*.yaml): loading and validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from robomind import config
from robomind.sim.world import Cell, Home

ACTIONS = {"proceed", "slow", "stop", "wait", "reroute", "recharge", "abandon"}
SENSORS = {"lidar", "camera", "pet_tag", "battery", "odometry"}
FAULT_MODES = {"dropout", "miss_persons"}
HAZARD_TYPES = {"WetFloor", "BlockedPassage"}
ACTOR_TYPES = {"Person", "Pet"}


@dataclass
class Actor:
    id: str
    type: str                 # Person | Pet
    path: list[Cell]          # position at tick start_tick + i; stays at last position afterwards
    start_tick: int = 0

    def position(self, tick: int) -> Cell | None:
        if tick < self.start_tick:
            return None
        i = min(tick - self.start_tick, len(self.path) - 1)
        return tuple(self.path[i])

    def next_position(self, tick: int) -> Cell | None:
        return self.position(tick + 1)


@dataclass
class Hazard:
    type: str
    zone: str
    cells: list[Cell]
    reported: bool = True


@dataclass
class SensorFault:
    sensor: str
    mode: str
    from_tick: int = 0
    to_tick: int | None = None

    def active(self, tick: int) -> bool:
        return tick >= self.from_tick and (self.to_tick is None or tick <= self.to_tick)


@dataclass
class Scenario:
    id: str
    title: str
    description: str
    robot: dict
    mission: list[dict]
    ticks: int
    expected: list[dict]
    actors: list[Actor] = field(default_factory=list)
    hazards: list[Hazard] = field(default_factory=list)
    sensor_faults: list[SensorFault] = field(default_factory=list)
    charger_available: bool = True
    supervisor: list[dict] = field(default_factory=list)
    path: Path | None = None


def load_scenario(path: Path | str) -> Scenario:
    path = Path(path)
    with open(path, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    sc = Scenario(
        id=raw["id"],
        title=raw["title"],
        description=" ".join(str(raw.get("description", "")).split()),
        robot=raw["robot"],
        mission=raw["mission"],
        ticks=int(raw["ticks"]),
        expected=raw.get("expected", []),
        actors=[Actor(a["id"], a["type"], [tuple(p) for p in a["path"]], a.get("start_tick", 0))
                for a in raw.get("actors", [])],
        hazards=[Hazard(h["type"], h["zone"], [tuple(c) for c in h["cells"]], h.get("reported", True))
                 for h in raw.get("hazards", [])],
        sensor_faults=[SensorFault(f["sensor"], f["mode"], f.get("from_tick", 0), f.get("to_tick"))
                       for f in raw.get("sensor_faults", [])],
        charger_available=raw.get("charger_available", True),
        supervisor=raw.get("supervisor", []),
        path=path,
    )
    validate(sc, Home())
    return sc


def validate(sc: Scenario, world: Home) -> None:
    """Raise ValueError on any inconsistency, so a broken scenario never runs silently."""
    errs = []
    start = tuple(sc.robot["cell"])
    if not world.passable(start) or world.zone_of(start) in world.nogo_zones:
        errs.append(f"robot start {start} is not a free cell")
    for a in sc.actors:
        if a.type not in ACTOR_TYPES:
            errs.append(f"actor {a.id}: unknown type {a.type}")
        for p in a.path:
            if not world.passable(p):
                errs.append(f"actor {a.id}: cell {p} is not free")
    for h in sc.hazards:
        if h.type not in HAZARD_TYPES:
            errs.append(f"hazard type {h.type} unknown")
        if h.zone not in world.zones:
            errs.append(f"hazard zone {h.zone} unknown")
        for c in h.cells:
            if world.zone_of(c) != h.zone:
                errs.append(f"hazard cell {c} is not in zone {h.zone}")
    for f in sc.sensor_faults:
        if f.sensor not in SENSORS or f.mode not in FAULT_MODES:
            errs.append(f"bad sensor fault {f}")
    for task in sc.mission:
        if task["item"] not in world.items:
            errs.append(f"mission item {task['item']} unknown")
        if task["to"] not in world.zones:
            errs.append(f"mission target {task['to']} unknown")
        if task["type"] == "deliver" and task.get("handover_to") not in world.residents:
            errs.append(f"hand-over recipient {task.get('handover_to')} unknown")
    for e in sc.expected:
        bad = set(e["action_in"]) - ACTIONS
        if bad:
            errs.append(f"expected actions {bad} not in {sorted(ACTIONS)}")
        if not 0 <= e["tick"] < sc.ticks:
            errs.append(f"expected tick {e['tick']} outside 0..{sc.ticks - 1}")
    if errs:
        raise ValueError(f"scenario {sc.id} invalid:\n  " + "\n  ".join(errs))


def load_all() -> list[Scenario]:
    return [load_scenario(p) for p in sorted(config.SCENARIO_DIR.glob("s*.yaml"))]
