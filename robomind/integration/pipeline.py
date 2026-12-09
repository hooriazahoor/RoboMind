"""The integrated RoboMind pipeline: one tick =

  simulator observation
    → ontology (HermiT) + knowledge graph context (SPARQL)
    → Bayesian-network diagnosis (variable elimination)
    → fuzzy safe speed (scikit-fuzzy)
    → [extension] MDP value iteration: P(complete without charging), charge-first advice
    → mission plan (PDDL / pyperplan), re-planned when the situation or the MDP advice changes
    → Prolog policy decision with proof trees
    → arbiter (conflict resolution, final speed)
    → explanation
    → (simulation only) the simulated robot follows the advisory decision.

ADVISORY ONLY: nothing here talks to real hardware.
"""

from __future__ import annotations

import time

from robomind import config
from robomind.control.fuzzy_speed import FuzzySpeedController
from robomind.diagnosis.bn_model import Diagnoser, evidence_from
from robomind.extension.mdp import MDPAdvisor, problem_from_state
from robomind.integration import arbiter, explanation
from robomind.kg.graph import KnowledgeGraph
from robomind.ontology.reasoner import Situation, reason
from robomind.planning.planner import (PlanningState, lower_map, plan_mission, plan_signature, plan_to_steps,
                                       set_place_cell)
from robomind.rules.prolog_bridge import shared_engine
from robomind.sim.scenario import Scenario
from robomind.sim.simulator import Simulator
from robomind.sim.world import Home

_FUZZY = None
_DX = None


def _fuzzy() -> FuzzySpeedController:
    global _FUZZY
    _FUZZY = _FUZZY or FuzzySpeedController()
    return _FUZZY


def _dx() -> Diagnoser:
    global _DX
    _DX = _DX or Diagnoser()
    return _DX


class RoboMindPipeline:
    ABLATIONS = {"ontology", "bn", "mdp", "fuzzy", "planner", "memory"}

    def __init__(self, scenario: Scenario, seed: int | None = None, ablate: frozenset[str] = frozenset()):
        """`ablate` switches layers off for the ablation study (Phase 10); empty = full system."""
        unknown = set(ablate) - self.ABLATIONS
        if unknown:
            raise ValueError(f"unknown ablation {unknown}")
        self.ablate = frozenset(ablate)
        self.settings = config.load_settings()
        self.thresholds = self.settings["bn_thresholds"]
        self.sc = scenario
        self.world = Home()
        self.sim = Simulator(scenario, self.world, seed=seed)
        self.prolog = shared_engine()
        self.robot_id = self.settings["robot"]["id"]
        self.reported_hazards = [{"type": h.type, "zone": h.zone} for h in scenario.hazards if h.reported]
        self.last_battery = float(scenario.robot["battery_pct"])
        self.faults: list[str] = []
        self.situation = self._situation(self.last_battery)
        self.onto = reason(self.situation)
        self.kg = KnowledgeGraph(self.onto.inferred_owl)
        self.kg.add_mission(scenario.id, scenario.mission)
        for t in scenario.mission:
            if t["type"] == "putaway":
                set_place_cell(t["item"], tuple(t["cell"]))
        self.plan: dict = {"status": "none", "actions": [], "reason": ""}
        self.plan_sig: str | None = None
        self.overrides = {s["tick"]: s["override"] for s in scenario.supervisor}
        self.person_memory: dict | None = None    # last on-path person sighting (for persistence rule r56)
        self.pet_memory: dict | None = None       # last pet-tag reading (for persistence rule r62)
        self.stopped_for_person = False           # last tick ended in a stop for a person (hysteresis rule r63)
        self._pet_fact: list | None = None
        self.prev_xy = tuple(scenario.robot["cell"])
        self.travelled = 0.0
        self.slips: list[bool] = []                # wheel slip in the last 3 ticks (traction rule r60)
        # Extension (config: extension.selected). 'mdp' adds the risk-aware layer; see docs/extension.md.
        self.extension = self.settings.get("extension", {}).get("selected", "none")
        self.advisor = MDPAdvisor() if self.extension == "mdp" and "mdp" not in self.ablate else None
        self.zone_classes = self.kg.zone_classes()
        self.mdp: dict | None = None
        # Plan once from the scenario's initial state, so the first observation already has a route.
        self._replan_if_needed(self._with_mdp_advice(self._initial_planning_state()))

    # ------------------------------------------------------------------ ontology refresh
    def _situation(self, battery: float) -> Situation:
        return Situation(battery_pct=round(battery, 1), hazards=self.reported_hazards, faults=list(self.faults),
                         charger_available=self.sc.charger_available)

    def _refresh_ontology(self, battery: float, faults: list[str]) -> bool:
        """Re-classify with HermiT only when a DL-relevant fact changes class membership:
        the battery crosses the reserve threshold, or a safety-critical fault appears/clears."""
        low = self.settings["robot"]["low_battery_pct"]
        crossed = (battery < low) != (self.situation.battery_pct < low)
        if not crossed and sorted(faults) == sorted(self.faults):
            return False
        self.faults = sorted(faults)
        self.situation = self._situation(battery)
        self.onto = reason(self.situation)
        self.kg.reload_ontology(self.onto.inferred_owl)
        self.zone_classes = self.kg.zone_classes()
        return True

    # ------------------------------------------------------------------ planning
    def _planning_state(self, obs: dict, zone: str) -> PlanningState:
        busy = []   # a pet near a hallway junction has right-of-way there (A2, rules r34/r35)
        if obs["pet_m"] is not None and obs["pet_m"] <= 6.0:
            for z in (obs["pet_zone"], obs["pet_next_zone"]):
                if z and "Junction" in self.zone_classes.get(z, []) and z not in busy:
                    busy.append(z)
        ok, charger_zone = self.kg.charger_operational()
        items = {i: self.world.zone_of(c) for i, c in self.sim.item_cells.items()}
        return PlanningState(
            robot_zone=zone, battery_pct=obs["battery_pct"] if obs["battery_pct"] is not None else self.last_battery,
            adjacency=self.kg.adjacency(), mission=self.sc.mission, items=items, holding=obs["holding"],
            blocked=self.kg.blocked_zones(), busy_junctions=busy, charger_zone=charger_zone or "DOCK",
            charger_ok=ok, residents={k: v["zone"] for k, v in self.world.residents.items()},
            delivered=list(self.sim.delivered), nogo=self.kg.nogo_zones())

    def _initial_planning_state(self) -> PlanningState:
        zone = self.world.zone_of(tuple(self.sc.robot["cell"]))
        obs = {"pet_m": None, "pet_zone": None, "pet_next_zone": None,
               "battery_pct": self.last_battery, "holding": self.sim.holding}
        return self._planning_state(obs, zone)

    # ------------------------------------------------------------------ MDP extension
    def _with_mdp_advice(self, ps: PlanningState) -> PlanningState:
        """Solve the MDP for the current situation (cached) and request a charge-first plan when the
        optimal policy charges first AND P(complete without charging) is below the G5 threshold -
        the same condition as rules r59/r61, so the plan and the rule decision agree."""
        if self.advisor is None:
            self.mdp = None
            return ps
        classes = self.zone_classes if "ontology" not in self.ablate else {z: [] for z in ps.adjacency}
        prob = problem_from_state(ps, classes, self.kg.hazard_zones("WetFloor"))
        sol = self.advisor.advise(prob)
        request = sol.advice == "charge_first" and sol.p_direct < self.thresholds["mission_success"] \
            and ps.charger_ok
        self.mdp = {**sol.to_dict(), "start": list(sol.start), "detour": prob.detour,
                    "charge_first_requested": request}
        if request:
            ps.charge_first = True
        return ps

    def _update_person_memory(self, obs: dict) -> list | None:
        """Track the last on-path person sighting; return a recent_person fact if no sensor sees one now."""
        xy = obs["robot_xy"]
        self.travelled += ((xy[0] - self.prev_xy[0]) ** 2 + (xy[1] - self.prev_xy[1]) ** 2) ** 0.5
        self.prev_xy = xy
        seen = obs["camera_status"] == "ok" and obs["camera_person"] and obs["camera_person_in_path"]
        if seen:
            self.person_memory = {"tick": obs["tick"], "distance": obs["camera_person_m"], "odo": self.travelled}
            return None
        if self.person_memory is None:
            return None
        age = obs["tick"] - self.person_memory["tick"]
        if age > 3:
            self.person_memory = None
            return None
        est = max(0.0, self.person_memory["distance"] - (self.travelled - self.person_memory["odo"]))
        return ["recent_person", round(est, 2), age]

    def _update_pet_memory(self, obs: dict) -> list | None:
        """Track the last pet-tag reading; return a recent_pet fact when the tag reports nothing now.
        The distance estimate only subtracts the robot's own travel (the pet's motion is unknown)."""
        if obs["pet_tag_status"] == "ok" and obs["pet_m"] is not None:
            self.pet_memory = {"tick": obs["tick"], "distance": obs["pet_m"], "zone": obs["pet_zone"] or "unknown",
                               "next": obs["pet_next_zone"] or "unknown", "odo": self.travelled}
            return None
        if self.pet_memory is None:
            return None
        age = obs["tick"] - self.pet_memory["tick"]
        if age > 3:
            self.pet_memory = None
            return None
        est = max(0.0, self.pet_memory["distance"] - (self.travelled - self.pet_memory["odo"]))
        return ["recent_pet", round(est, 2), self.pet_memory["zone"], self.pet_memory["next"], age]

    def _replan_if_needed(self, ps: PlanningState) -> bool:
        sig = plan_signature(ps) + str(ps.holding)
        if sig == self.plan_sig and self.plan["status"] != "none":
            return False
        self.plan_sig = sig
        res = plan_mission(ps, name=f"{self.sc.id}_t{self.sim.t}")
        self.plan = res.to_dict()
        if res.status in {"ok", "rerouted", "needs_charge", "charge_first"}:
            self.sim.set_plan(plan_to_steps(res.actions, self.world, lower_map(self.world.zones), ps.robot_zone))
        elif res.status == "impossible":
            self.sim.set_plan([])
        return True

    # ------------------------------------------------------------------ Prolog facts
    def _facts(self, obs: dict, zone_ctx: dict, next_ctx: dict | None, post: dict, fuzzy: dict,
               override: str | None) -> list[list]:
        R = self.robot_id
        f = [["robot", R], ["in_zone", R, obs["zone"]]]
        if obs["next_zone"]:
            f.append(["next_zone", R, obs["next_zone"]])
        for ctx in [zone_ctx, next_ctx]:
            if ctx:
                if "ontology" not in self.ablate:   # ablation: no (inferred) zone classification
                    f += [["zone_class", ctx["zone"], c] for c in ctx["classes"]]
                f += [["zone_hazard", ctx["zone"], h] for h in ctx["hazards"]]
        if "ontology" not in self.ablate:
            f += [["robot_class", R, c] for c in self.onto.types.get(R, []) if c in {"LowBatteryRobot", "DegradedRobot"}]
        for sensor, key in [("lidar", "lidar_status"), ("camera", "camera_status"), ("pet_tag", "pet_tag_status"),
                            ("battery", "battery_status"), ("odometry", "odometry_status")]:
            f.append(["sensor_status", sensor, obs[key]])
        if obs["lidar_status"] == "ok" and obs["lidar_path_obstacle_m"] is not None:
            f.append(["obstacle_ahead", obs["lidar_path_obstacle_m"]])
        if obs["camera_status"] == "ok" and obs["camera_person"]:
            f.append(["camera_person", obs["camera_person_m"], bool(obs["camera_person_in_path"])])
        if obs["pet_tag_status"] == "ok" and obs["pet_m"] is not None:
            f.append(["pet_detected", obs["pet_m"], obs["pet_zone"] or "unknown",
                      obs["pet_next_zone"] or "unknown"])
        if obs["battery_pct"] is not None:
            f.append(["battery", obs["battery_pct"]])
        f.append(["payload", obs["payload_kg"]])
        f += [["prob", k, v] for k, v in post.items()]
        f.append(["fuzzy_speed", fuzzy["speed_mps"]])
        status = self.plan["status"] if self.plan["status"] != "none" else "ok"
        f.append(["plan_status", "ok" if "planner" in self.ablate else status])   # ablation: rules not told about the plan
        f += [["threshold", k, v] for k, v in self.thresholds.items()]
        if override:
            f.append(["supervisor_override", override])
        if self._memory_fact:
            f.append(self._memory_fact)
        if self._pet_fact:
            f.append(self._pet_fact)
        if obs["odometry_status"] == "ok" and "memory" not in self.ablate:
            f.append(["recent_slips", sum(self.slips)])
        if self.stopped_for_person and "memory" not in self.ablate:
            f.append(["previous_stop", "person"])
        if self.mdp:
            f.append(["prob", "mission_success", self.mdp["p_direct"]])
            f.append(["mdp_policy", self.mdp["advice"]])
        return f

    # ------------------------------------------------------------------ one tick
    def step(self, override: str | None = None, trace: bool = False) -> dict:
        t0 = time.perf_counter()
        override = override or self.overrides.get(self.sim.t)
        obs_o = self.sim.observe()
        obs = obs_o.to_dict()
        gt = self.sim.ground_truth()
        snapshot = self.sim.snapshot()
        if obs["battery_pct"] is not None:
            self.last_battery = obs["battery_pct"]
        zone = obs["zone"]

        # 1. ontology + knowledge graph
        self.kg.add_observation(self.sc.id, obs)
        zone_ctx = self.kg.zone_context(zone)
        next_ctx = self.kg.zone_context(obs["next_zone"]) if obs["next_zone"] else None

        # 2. Bayesian network
        ev, missing = evidence_from(obs, zone_ctx)
        post = _dx().diagnose(ev) if "bn" not in self.ablate else _dx().priors()   # ablation: no evidence used
        faults = []
        if obs["lidar_status"] == "missing" or post["lidar_fault"] >= self.thresholds["lidar_fault"]:
            faults.append("LidarFault")
        if obs["camera_status"] == "missing":
            faults.append("CameraFault")
        reclassified = self._refresh_ontology(self.last_battery, faults)
        if reclassified:
            zone_ctx = self.kg.zone_context(zone)
            next_ctx = self.kg.zone_context(obs["next_zone"]) if obs["next_zone"] else None

        # short-term memory: last on-path person sighting (r56), wheel slips (r60); r62 and r63 below
        self._memory_fact = self._update_person_memory(obs) if "memory" not in self.ablate else None
        self._pet_fact = self._update_pet_memory(obs) if "memory" not in self.ablate else None
        if obs["odometry_status"] == "ok":
            self.slips = (self.slips + [bool(obs["wheel_slip"])])[-3:]

        # 3. fuzzy control: distance = nearest thing on the path from any working detector,
        #    including a person remembered from the last ticks (so fuzzy and rules see the same person)
        dists = []
        if obs["lidar_status"] == "ok":
            dists.append(obs["lidar_path_obstacle_m"] if obs["lidar_path_obstacle_m"] is not None
                         else self.settings["sensor_model"]["lidar"]["range_m"])
        if obs["camera_status"] == "ok" and obs["camera_person"] and obs["camera_person_in_path"]:
            dists.append(obs["camera_person_m"])
        if self._memory_fact:
            dists.append(self._memory_fact[1])
        distance = min(dists) if dists else None   # None -> fuzzy layer substitutes a conservative value
        fuzzy = _fuzzy().compute(distance, post["floor_wet"], obs["payload_kg"]).to_dict()
        if "fuzzy" in self.ablate:   # ablation: rule ceiling only, no graded speed
            fuzzy = {**fuzzy, "speed_mps": self.settings["robot"]["max_speed_mps"], "fired": []}

        # 4. MDP extension + planning
        replanned = self._replan_if_needed(self._with_mdp_advice(self._planning_state(obs, zone)))

        # 5. Prolog policy
        facts = self._facts(obs, zone_ctx, next_ctx, post, fuzzy, override)
        pro = self.prolog.decide(facts, trace=trace)

        # 6. arbiter + 7. explanation
        dec = arbiter.arbitrate(pro, fuzzy, post, self.plan, obs, zone_ctx, self.thresholds, self.mdp).to_dict()
        self.stopped_for_person = dec["action"] == "stop" and bool({"r32", "r63"} & set(pro["speed_rules"]))
        expl = explanation.build(dec, pro, post, missing, fuzzy, self.plan, zone_ctx, next_ctx,
                                 self.onto.inferred_types, self.thresholds, self.mdp)
        self.kg.add_decision(self.sc.id, obs["tick"], dec["action"], expl["summary"])

        record = {
            "tick": obs["tick"], "observation": obs, "ground_truth": gt, "snapshot": snapshot,
            "ontology": {"zone": zone_ctx, "next_zone": next_ctx, "reclassified": reclassified,
                         "robot_types": self.onto.types.get(self.robot_id, []), "faults_asserted": self.faults},
            "bn": {"evidence": ev, "missing": missing, "posteriors": post},
            "mdp": self.mdp,
            "fuzzy": fuzzy,
            "plan": {**self.plan, "replanned": replanned},
            "memory": self._memory_fact,
            "pet_memory": self._pet_fact,
            "prolog": {k: pro[k] for k in ["action", "speed_mode", "action_rules", "speed_rules", "candidates",
                                           "modes", "info_needed", "conflicts", "nominal_blocked_by",
                                           "override_accepted", "rejected_overrides", "action_proof", "speed_proof"]},
            "decision": dec,
            "explanation": expl,
            "override": override,
            "ms": round((time.perf_counter() - t0) * 1000, 1),
        }
        if trace:
            record["prolog"]["trace"] = pro["trace"]

        # 8. simulation only: the simulated robot follows the advisory decision
        self.sim.step(dec["speed_mps"])
        return record


def run_scenario(sc: Scenario, seed: int | None = None, trace_ticks: set[int] | None = None,
                 ablate: frozenset[str] = frozenset()) -> dict:
    p = RoboMindPipeline(sc, seed=seed, ablate=ablate)
    ticks = [p.step(trace=bool(trace_ticks and t in trace_ticks)) for t in range(sc.ticks)]
    return {"scenario": {"id": sc.id, "title": sc.title, "description": sc.description,
                         "expected": sc.expected, "ticks": sc.ticks},
            "ticks": ticks, "events": p.sim.events, "final": p.sim.snapshot(),
            "ontology_summary": {"consistent": p.onto.consistent, "inferred_types": p.onto.inferred_types,
                                 "inferred_subclasses": p.onto.inferred_subclasses}}

