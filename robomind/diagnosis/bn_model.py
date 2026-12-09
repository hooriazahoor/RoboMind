"""Bayesian network for uncertain situation and fault diagnosis (pgmpy).

Structure (11 nodes) - every arc is a causal engineering assumption:

    ZoneTraffic ──► PersonInPath ──► CameraPerson
         │               │   ╲
         │               │    ╲──────────────► CollisionRisk ◄── FloorWet ──► WetReport
         ▼               ▼                          ▲                 │
    ForkliftNear ──► LidarObstacle ◄── LidarFault   │                 └──► WheelSlip
         │  ╲________________________________________│
         ▼
    BeaconForklift

* ZoneTraffic (shared / vehicle_only) comes from the ontology (PedestrianSharedZone vs
  VehicleOnlyZone) and sets the prior chance of meeting a person or a forklift.
* Hidden causes: PersonInPath, ForkliftNear, LidarFault, FloorWet.
* Sensor effects: CameraPerson, LidarObstacle, BeaconForklift, WetReport (knowledge graph
  hazard report), WheelSlip (odometry).
* CollisionRisk summarises the hazard for the supervisor.

All CPT values below are STATED EXPERT ASSUMPTIONS (EA-1..EA-11, docs/assumptions.md), not taken
from the simulator. Phase-5 experiments learn the same CPTs from SYNTHETIC simulator logs and
compare.
"""

from __future__ import annotations

import warnings

import numpy as np
from pgmpy.factors.discrete import State, TabularCPD
from pgmpy.inference import VariableElimination
from pgmpy.models import DiscreteBayesianNetwork
from pgmpy.sampling import BayesianModelSampling

warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=UserWarning, module="pgmpy")

YN = ["yes", "no"]
EDGES = [
    ("ZoneTraffic", "PersonInPath"), ("ZoneTraffic", "ForkliftNear"),
    ("PersonInPath", "CameraPerson"),
    ("PersonInPath", "LidarObstacle"), ("ForkliftNear", "LidarObstacle"), ("LidarFault", "LidarObstacle"),
    ("ForkliftNear", "BeaconForklift"),
    ("FloorWet", "WetReport"), ("FloorWet", "WheelSlip"),
    ("PersonInPath", "CollisionRisk"), ("ForkliftNear", "CollisionRisk"), ("FloorWet", "CollisionRisk"),
]

# Documentation of each CPT: where the numbers come from (shown in the report and dashboard).
CPT_SOURCES = {
    "ZoneTraffic": "EA-1: uninformative prior 0.5/0.5; always observed from the ontology in practice.",
    "PersonInPath": "EA-2: a person is in the path 15 % of the time in pedestrian-shared zones, 2 % in "
                    "vehicle-only lanes (pedestrians should not be there but sometimes are).",
    "ForkliftNear": "EA-3: forklifts are near 20 % of the time in vehicle lanes, 5 % in shared zones.",
    "LidarFault": "EA-4: a LiDAR fault (dirty window, low-reflectivity target, cable) affects 2 % of ticks.",
    "FloorWet": "EA-5: floor wet 5 % of the time (cleaning, spills, condensation near dock doors).",
    "CameraPerson": "EA-6: person detector recall 0.90, false-positive rate 0.05 (typical of an embedded "
                    "CNN person detector; deliberately not the simulator's own values).",
    "LidarObstacle": "EA-7: a healthy LiDAR returns a person/forklift on the path with p=0.95 and gives a "
                     "spurious return 3 % of the time; a faulty LiDAR sees people only 20 % of the time "
                     "(dark clothing) and forklifts 60 % (large metal targets).",
    "BeaconForklift": "EA-8: UWB beacon detection 0.95 when near, false alarm 0.02.",
    "WetReport": "EA-9: staff report 70 % of wet floors; 1 % stale/false reports.",
    "WheelSlip": "EA-10: wheel slip detected on 60 % of wet ticks, 5 % of dry ticks (turning, bumps).",
    "CollisionRisk": "EA-11: risk table by expert judgement: a person in the path dominates, a forklift "
                     "adds, a wet floor adds (longer braking distance).",
}


def build_model() -> DiscreteBayesianNetwork:
    m = DiscreteBayesianNetwork(EDGES)
    sn = lambda v, states: {v: states}
    cpds = [
        TabularCPD("ZoneTraffic", 2, [[0.5], [0.5]], state_names=sn("ZoneTraffic", ["shared", "vehicle_only"])),
        TabularCPD("PersonInPath", 2, [[0.15, 0.02], [0.85, 0.98]], evidence=["ZoneTraffic"], evidence_card=[2],
                   state_names={"PersonInPath": YN, "ZoneTraffic": ["shared", "vehicle_only"]}),
        TabularCPD("ForkliftNear", 2, [[0.05, 0.20], [0.95, 0.80]], evidence=["ZoneTraffic"], evidence_card=[2],
                   state_names={"ForkliftNear": YN, "ZoneTraffic": ["shared", "vehicle_only"]}),
        TabularCPD("LidarFault", 2, [[0.02], [0.98]], state_names=sn("LidarFault", YN)),
        TabularCPD("FloorWet", 2, [[0.05], [0.95]], state_names=sn("FloorWet", YN)),
        TabularCPD("CameraPerson", 2, [[0.90, 0.05], [0.10, 0.95]], evidence=["PersonInPath"], evidence_card=[2],
                   state_names={"CameraPerson": YN, "PersonInPath": YN}),
        # columns: PersonInPath x ForkliftNear x LidarFault (yes/no each, pgmpy order)
        TabularCPD("LidarObstacle", 2,
                   [[0.65, 0.97, 0.20, 0.95, 0.60, 0.95, 0.10, 0.03],
                    [0.35, 0.03, 0.80, 0.05, 0.40, 0.05, 0.90, 0.97]],
                   evidence=["PersonInPath", "ForkliftNear", "LidarFault"], evidence_card=[2, 2, 2],
                   state_names={"LidarObstacle": YN, "PersonInPath": YN, "ForkliftNear": YN, "LidarFault": YN}),
        TabularCPD("BeaconForklift", 2, [[0.95, 0.02], [0.05, 0.98]], evidence=["ForkliftNear"], evidence_card=[2],
                   state_names={"BeaconForklift": YN, "ForkliftNear": YN}),
        TabularCPD("WetReport", 2, [[0.70, 0.01], [0.30, 0.99]], evidence=["FloorWet"], evidence_card=[2],
                   state_names={"WetReport": YN, "FloorWet": YN}),
        TabularCPD("WheelSlip", 2, [[0.60, 0.05], [0.40, 0.95]], evidence=["FloorWet"], evidence_card=[2],
                   state_names={"WheelSlip": YN, "FloorWet": YN}),
        # columns: PersonInPath x ForkliftNear x FloorWet, first column = (yes, yes, yes)
        # rows: high, medium, low
        TabularCPD("CollisionRisk", 3,
                   [[0.80, 0.65, 0.55, 0.40, 0.20, 0.10, 0.05, 0.01],
                    [0.18, 0.30, 0.35, 0.40, 0.40, 0.30, 0.15, 0.02],
                    [0.02, 0.05, 0.10, 0.20, 0.40, 0.60, 0.80, 0.97]],
                   evidence=["PersonInPath", "ForkliftNear", "FloorWet"], evidence_card=[2, 2, 2],
                   state_names={"CollisionRisk": ["high", "medium", "low"], "PersonInPath": YN,
                                "ForkliftNear": YN, "FloorWet": YN}),
    ]
    m.add_cpds(*cpds)
    assert m.check_model()
    return m


# ---------------------------------------------------------------- evidence from a tick
def evidence_from(obs: dict, zone_ctx: dict) -> tuple[dict, list[str]]:
    """Map an observation + knowledge-graph zone context to BN evidence.

    A missing sensor gives NO evidence for its node (the node is summed out); the list of
    unobserved sensor nodes is returned so explanations can say what was missing.
    """
    ev, missing = {}, []
    ev["ZoneTraffic"] = "shared" if "PedestrianSharedZone" in zone_ctx.get("classes", []) else "vehicle_only"
    ev["WetReport"] = "yes" if "WetFloor" in zone_ctx.get("hazards", []) else "no"
    if obs["camera_status"] == "ok":
        ev["CameraPerson"] = "yes" if obs["camera_person"] and obs["camera_person_in_path"] else "no"
    else:
        missing.append("CameraPerson")
    if obs["lidar_status"] == "ok":
        d = obs["lidar_path_obstacle_m"]
        ev["LidarObstacle"] = "yes" if d is not None else "no"
    else:
        missing.append("LidarObstacle")
    if obs["beacon_status"] == "ok":
        ev["BeaconForklift"] = "yes" if obs["forklift_m"] is not None and obs["forklift_m"] <= 8.0 else "no"
    else:
        missing.append("BeaconForklift")
    if obs["odometry_status"] == "ok":
        ev["WheelSlip"] = "yes" if obs["wheel_slip"] else "no"
    else:
        missing.append("WheelSlip")
    return ev, missing


class Diagnoser:
    """Exact inference (variable elimination) used by the pipeline at every tick."""

    QUERIES = {"person_in_path": ("PersonInPath", "yes"), "forklift_near": ("ForkliftNear", "yes"),
               "lidar_fault": ("LidarFault", "yes"), "floor_wet": ("FloorWet", "yes"),
               "collision_risk_high": ("CollisionRisk", "high")}

    def __init__(self, model: DiscreteBayesianNetwork | None = None):
        self.model = model or build_model()
        self.ve = VariableElimination(self.model)

    def posterior(self, var: str, evidence: dict) -> dict[str, float]:
        f = self.ve.query([var], evidence=evidence, show_progress=False)
        return {s: float(p) for s, p in zip(f.state_names[var], f.values)}

    def diagnose(self, evidence: dict) -> dict[str, float]:
        out = {}
        for key, (var, state) in self.QUERIES.items():
            out[key] = round(self.posterior(var, evidence)[state], 4)
        return out

    def priors(self) -> dict[str, float]:
        return self.diagnose({})


# ---------------------------------------------------------------- approximate inference
def sample_posterior(model, var: str, state: str, evidence: dict, n: int, method: str, seed: int) -> float:
    """Estimate P(var=state | evidence) by likelihood weighting or rejection sampling."""
    sampler = BayesianModelSampling(model)
    ev = [State(k, v) for k, v in evidence.items()]
    if method == "likelihood_weighting":
        df = sampler.likelihood_weighted_sample(evidence=ev, size=n, seed=seed, show_progress=False, n_jobs=1)
        w = df["_weight"].to_numpy()
        return float(w[(df[var] == state).to_numpy()].sum() / w.sum())
    if method == "rejection":
        df = sampler.rejection_sample(evidence=ev, size=n, seed=seed, show_progress=False)
        return float((df[var] == state).mean())
    raise ValueError(method)


def d_separated(model, a: str, b: str, observed: list[str]) -> bool:
    return not model.is_dconnected(a, b, observed=observed)


def network_summary(model) -> dict:
    return {"nodes": sorted(model.nodes()), "edges": [list(e) for e in model.edges()],
            "n_nodes": len(model.nodes()), "n_edges": len(model.edges()),
            "cpd_sources": CPT_SOURCES}


def cpd_table(model, var: str) -> dict:
    cpd = model.get_cpds(var)
    return {"variable": var, "states": cpd.state_names[var], "evidence": cpd.variables[1:],
            "evidence_states": {v: cpd.state_names[v] for v in cpd.variables[1:]},
            "values": np.round(cpd.get_values(), 4).tolist(), "source": CPT_SOURCES[var]}
