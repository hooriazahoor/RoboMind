"""Static home world: grid, zones, connectivity, no-go zones and path finding.

Grid cells are 1 m squares. A cell belongs to exactly one zone (or is a wall).
Zones with a permanent DropOff hazard (the stair landing) are never entered by the robot.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from robomind import config

Cell = tuple[int, int]  # (x, y)
IMPASSABLE = {"#"}
NO_GO_HAZARDS = {"DropOff"}


@dataclass
class Zone:
    id: str
    symbol: str
    kind: str
    width_m: float
    resident_activity: bool
    cells: list[Cell] = field(default_factory=list)

    @property
    def anchor(self) -> Cell:
        """Representative cell: the zone cell closest to the zone centroid."""
        cx = sum(c[0] for c in self.cells) / len(self.cells)
        cy = sum(c[1] for c in self.cells) / len(self.cells)
        return min(self.cells, key=lambda c: (c[0] - cx) ** 2 + (c[1] - cy) ** 2)


class Home:
    """Loads config/home.yaml and answers spatial questions."""

    def __init__(self, path: Path | None = None):
        path = path or config.CONFIG_DIR / "home.yaml"
        with open(path, encoding="utf-8") as fh:
            spec = yaml.safe_load(fh)
        self.spec = spec
        self.grid: list[str] = spec["grid"]
        self.height = len(self.grid)
        self.width = len(self.grid[0])
        if any(len(row) != self.width for row in self.grid):
            raise ValueError("home grid rows must all have the same length")

        symbol_to_zone = {}
        self.zones: dict[str, Zone] = {}
        for zid, z in spec["zones"].items():
            zone = Zone(zid, str(z["symbol"]), z["kind"], float(z["width_m"]), bool(z["resident_activity"]))
            self.zones[zid] = zone
            symbol_to_zone[zone.symbol] = zid

        self.cell_zone: dict[Cell, str] = {}
        for y, row in enumerate(self.grid):
            for x, ch in enumerate(row):
                if ch in IMPASSABLE:
                    continue
                if ch not in symbol_to_zone:
                    raise ValueError(f"unknown grid symbol {ch!r} at {(x, y)}")
                zid = symbol_to_zone[ch]
                self.cell_zone[(x, y)] = zid
                self.zones[zid].cells.append((x, y))

        self.items: dict[str, dict] = spec.get("items", {})
        self.residents: dict[str, dict] = spec.get("residents", {})
        self.charger = spec["charger"]
        self.static_hazards: list[dict] = spec.get("static_hazards", [])
        self.nogo_zones: set[str] = {h["zone"] for h in self.static_hazards if h["type"] in NO_GO_HAZARDS}

    # ------------------------------------------------------------------ queries
    def zone_of(self, cell: Cell) -> str | None:
        return self.cell_zone.get((int(round(cell[0])), int(round(cell[1]))))

    def passable(self, cell: Cell) -> bool:
        return cell in self.cell_zone

    def neighbours(self, cell: Cell) -> list[Cell]:
        x, y = cell
        cand = [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        return [c for c in cand if self.passable(c)]

    def adjacency(self) -> dict[str, set[str]]:
        """Zone graph: two zones are connected if any of their cells are 4-neighbours."""
        adj: dict[str, set[str]] = {z: set() for z in self.zones}
        for cell, zid in self.cell_zone.items():
            for n in self.neighbours(cell):
                other = self.cell_zone[n]
                if other != zid:
                    adj[zid].add(other)
        return adj

    def free_cells(self) -> list[Cell]:
        """Cells the robot may occupy (every zone except the no-go zones)."""
        return [c for c, z in self.cell_zone.items() if z not in self.nogo_zones]

    def path(self, start: Cell, goal: Cell, allowed_zones: set[str] | None = None,
             blocked: set[Cell] | None = None) -> list[Cell]:
        """Shortest 4-connected cell path (BFS). Returns [] if unreachable.

        allowed_zones restricts travel to those zones (used to follow a planner's zone route).
        No-go zones (stair landing) are never entered.
        """
        blocked = blocked or set()
        if start == goal:
            return [start]
        frontier = deque([start])
        parent: dict[Cell, Cell | None] = {start: None}
        while frontier:
            cur = frontier.popleft()
            for n in self.neighbours(cur):
                if n in parent or n in blocked or self.cell_zone[n] in self.nogo_zones:
                    continue
                if allowed_zones is not None and self.cell_zone[n] not in allowed_zones:
                    continue
                parent[n] = cur
                if n == goal:
                    out = [n]
                    while parent[out[-1]] is not None:
                        out.append(parent[out[-1]])
                    return out[::-1]
                frontier.append(n)
        return []
