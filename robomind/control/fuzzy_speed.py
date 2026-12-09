"""Mamdani fuzzy controller for the domestic service robot's safe speed (scikit-fuzzy), plus a
crisp baseline.

Inputs
  obstacle_distance  m, 0-8    nearest obstacle/person/pet on the path (LiDAR/camera)
  floor_slip         0-1       P(FloorWet) from the Bayesian network
  payload            kg, 0-10  (carried item: a mug, a medicine box, a laundry basket)
Output
  safe_speed         m/s, 0-1.0  (centroid defuzzification)

Membership-function justification (see docs/fuzzy_design.md for the full argument):
  * distance: stopping distance at maximum speed is 0.93 m (assumptions A3-A5) -> "near" is
    fully true up to 0.6 m and gone by 1.5 m (the G1 person-stop distance); "far" starts at
    the 3 m caution distance (G2) region and is complete at 4 m.
  * floor_slip: the BN posterior is a belief, so "dry"/"wet" cross 0.5 where the rule layer's
    threshold sits; "damp" covers the uncertain middle.
  * payload: "heavy" reaches 0.5 membership at 5 kg (assumption A6); max payload is 10 kg.
  * speed: "cruise" peaks at the 0.8 m/s nominal speed, "slow" at the 0.5 m/s reduced ceiling,
    "creep" at the 0.2 m/s creep ceiling (A8).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import skfuzzy as fuzz
from skfuzzy import control as ctrl

DIST = np.arange(0, 8.001, 0.02)
SLIP = np.arange(0, 1.001, 0.01)
LOAD = np.arange(0, 10.001, 0.05)
SPEED = np.arange(0, 1.0001, 0.005)

MF = {
    "obstacle_distance": {"near": ("trap", [0, 0, 0.6, 1.5]), "medium": ("tri", [1.0, 2.0, 3.5]),
                          "far": ("trap", [2.5, 4.0, 8, 8])},
    "floor_slip": {"dry": ("trap", [0, 0, 0.15, 0.4]), "damp": ("tri", [0.2, 0.5, 0.8]),
                   "wet": ("trap", [0.6, 0.85, 1, 1])},
    "payload": {"light": ("trap", [0, 0, 1.5, 3]), "medium": ("tri", [2, 4, 6]),
                "heavy": ("trap", [4, 6, 10, 10])},
    "safe_speed": {"stop": ("trap", [0, 0, 0.03, 0.12]), "creep": ("tri", [0.08, 0.2, 0.32]),
                   "slow": ("tri", [0.3, 0.5, 0.7]), "cruise": ("tri", [0.65, 0.8, 0.95]),
                   "fast": ("trap", [0.88, 0.97, 1.0, 1.0])},
}
UNIVERSE = {"obstacle_distance": DIST, "floor_slip": SLIP, "payload": LOAD, "safe_speed": SPEED}

# (id, antecedent as {variable: [terms]} - terms of one variable are OR-ed, variables AND-ed, consequent)
RULES = [
    ("F1", {"obstacle_distance": ["near"]}, "stop"),
    ("F2", {"obstacle_distance": ["medium"], "floor_slip": ["dry"], "payload": ["light"]}, "slow"),
    ("F3", {"obstacle_distance": ["medium"], "floor_slip": ["dry"], "payload": ["medium"]}, "slow"),
    ("F4", {"obstacle_distance": ["medium"], "floor_slip": ["dry"], "payload": ["heavy"]}, "creep"),
    ("F5", {"obstacle_distance": ["medium"], "floor_slip": ["damp"]}, "creep"),
    ("F6", {"obstacle_distance": ["medium"], "floor_slip": ["wet"]}, "creep"),
    ("F7", {"obstacle_distance": ["far"], "floor_slip": ["dry"], "payload": ["light"]}, "fast"),
    ("F8", {"obstacle_distance": ["far"], "floor_slip": ["dry"], "payload": ["medium"]}, "cruise"),
    ("F9", {"obstacle_distance": ["far"], "floor_slip": ["dry"], "payload": ["heavy"]}, "slow"),
    ("F10", {"obstacle_distance": ["far"], "floor_slip": ["damp"], "payload": ["light", "medium"]}, "slow"),
    ("F11", {"obstacle_distance": ["far"], "floor_slip": ["damp"], "payload": ["heavy"]}, "creep"),
    ("F12", {"obstacle_distance": ["far"], "floor_slip": ["wet"], "payload": ["light"]}, "slow"),
    ("F13", {"obstacle_distance": ["far"], "floor_slip": ["wet"], "payload": ["medium", "heavy"]}, "creep"),
    ("F14", {"floor_slip": ["wet"], "payload": ["heavy"]}, "creep"),
]
RULE_TEXT = {
    "F1": "IF obstacle is near THEN speed is stop",
    "F2": "IF obstacle is medium AND floor is dry AND payload is light THEN speed is slow",
    "F3": "IF obstacle is medium AND floor is dry AND payload is medium THEN speed is slow",
    "F4": "IF obstacle is medium AND floor is dry AND payload is heavy THEN speed is creep",
    "F5": "IF obstacle is medium AND floor is damp THEN speed is creep",
    "F6": "IF obstacle is medium AND floor is wet THEN speed is creep",
    "F7": "IF obstacle is far AND floor is dry AND payload is light THEN speed is fast",
    "F8": "IF obstacle is far AND floor is dry AND payload is medium THEN speed is cruise",
    "F9": "IF obstacle is far AND floor is dry AND payload is heavy THEN speed is slow",
    "F10": "IF obstacle is far AND floor is damp AND payload is light or medium THEN speed is slow",
    "F11": "IF obstacle is far AND floor is damp AND payload is heavy THEN speed is creep",
    "F12": "IF obstacle is far AND floor is wet AND payload is light THEN speed is slow",
    "F13": "IF obstacle is far AND floor is wet AND payload is medium or heavy THEN speed is creep",
    "F14": "IF floor is wet AND payload is heavy THEN speed is creep",
}


def _mf(universe, kind, params):
    return fuzz.trapmf(universe, params) if kind == "trap" else fuzz.trimf(universe, params)


def _build_system() -> ctrl.ControlSystem:
    ants = {name: ctrl.Antecedent(UNIVERSE[name], name) for name in ["obstacle_distance", "floor_slip", "payload"]}
    out = ctrl.Consequent(SPEED, "safe_speed", defuzzify_method="centroid")
    for name, var in [*ants.items(), ("safe_speed", out)]:
        for term, (kind, params) in MF[name].items():
            var[term] = _mf(UNIVERSE[name], kind, params)
    rules = []
    for rid, ante, cons in RULES:
        expr = None
        for var, terms in ante.items():
            t = ants[var][terms[0]]
            for extra in terms[1:]:
                t = t | ants[var][extra]
            expr = t if expr is None else expr & t
        rules.append(ctrl.Rule(expr, out[cons], label=rid))
    return ctrl.ControlSystem(rules)


@dataclass
class FuzzyResult:
    speed_mps: float
    inputs: dict
    memberships: dict          # variable -> term -> degree
    fired: list                # [(rule id, strength, consequent)] strength > 0, strongest first
    substituted: dict          # inputs replaced by conservative defaults (missing evidence)

    def to_dict(self) -> dict:
        return {"speed_mps": self.speed_mps, "inputs": self.inputs, "memberships": self.memberships,
                "fired": [{"rule": r, "strength": s, "consequent": c, "text": RULE_TEXT[r]} for r, s, c in self.fired],
                "substituted": self.substituted}


class FuzzySpeedController:
    # Conservative values used when an input is unknown (assignment rule: safe fallback).
    MISSING_DEFAULTS = {"obstacle_distance": 1.2, "floor_slip": 0.5, "payload": 10.0}

    def __init__(self):
        self.system = _build_system()

    def memberships(self, name: str, x: float) -> dict[str, float]:
        return {t: round(float(fuzz.interp_membership(UNIVERSE[name], _mf(UNIVERSE[name], k, p), x)), 4)
                for t, (k, p) in MF[name].items()}

    def compute(self, obstacle_distance: float | None, floor_slip: float | None, payload: float | None) -> FuzzyResult:
        raw = {"obstacle_distance": obstacle_distance, "floor_slip": floor_slip, "payload": payload}
        substituted = {k: self.MISSING_DEFAULTS[k] for k, v in raw.items() if v is None}
        x = {k: float(np.clip(v if v is not None else self.MISSING_DEFAULTS[k], UNIVERSE[k][0], UNIVERSE[k][-1]))
             for k, v in raw.items()}
        sim = ctrl.ControlSystemSimulation(self.system)
        for k, v in x.items():
            sim.input[k] = v
        sim.compute()
        speed = float(sim.output["safe_speed"])
        mu = {k: self.memberships(k, v) for k, v in x.items()}
        fired = []
        for rid, ante, cons in RULES:
            strength = min(max(mu[var][t] for t in terms) for var, terms in ante.items())
            if strength > 0:
                fired.append((rid, round(strength, 4), cons))
        fired.sort(key=lambda r: -r[1])
        return FuzzyResult(round(speed, 3), {k: round(v, 3) for k, v in x.items()}, mu, fired, substituted)


def crisp_speed(obstacle_distance: float, floor_slip: float, payload: float) -> float:
    """Crisp threshold baseline (what a hand-tuned state machine would do)."""
    if obstacle_distance < 1.2:
        return 0.0
    wet, heavy = floor_slip >= 0.5, payload >= 5.0
    if wet and heavy:
        return 0.2
    if obstacle_distance < 3.0 or wet or heavy:
        return 0.5
    return 1.0
