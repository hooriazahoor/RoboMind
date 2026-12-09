"""Decision arbiter: combines the layers into one advisory decision and resolves disagreements.

Resolution policy (safety dominance), applied in this order:
  1. Hard safety rules (Prolog) decide the ACTION. A supervisor override is accepted only if the
     rule layer does not veto it (r48/r49).
  2. SPEED = min(fuzzy speed, ceiling of the Prolog speed mode); stop / wait / abandon -> 0.
     The more cautious layer always wins on speed.
  3. When the Bayesian network and a direct sensor rule disagree about a person, the dangerous
     hypothesis is kept (the robot slows/stops) and the disagreement is shown to the supervisor.
  4. The plan never overrides a safety decision: a valid plan is paused while the rules say stop/wait.
  5. When the risk-aware MDP (extension) and the deterministic plan disagree about charging, the
     more cautious option (charge) is preferred and the disagreement is shown.
Every detected disagreement is recorded with the resolution that was applied.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from robomind import config

ZERO_SPEED_ACTIONS = {"stop", "wait", "abandon"}


@dataclass
class Conflict:
    id: str
    layers: list[str]
    description: str
    resolution: str


@dataclass
class Decision:
    action: str
    speed_mps: float
    speed_mode: str
    ceiling_mps: float
    fuzzy_mps: float
    conflicts: list[Conflict] = field(default_factory=list)
    info_needed: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["conflicts"] = [asdict(c) for c in self.conflicts]
        return d


def arbitrate(prolog: dict, fuzzy: dict, posteriors: dict, plan: dict, obs: dict, zone_ctx: dict,
              thresholds: dict, mdp: dict | None = None) -> Decision:
    ceilings = config.load_settings()["speed_ceiling"]
    action, mode = prolog["action"], prolog["speed_mode"]
    ceiling = float(ceilings[mode])
    fz = float(fuzzy["speed_mps"])
    speed = 0.0 if action in ZERO_SPEED_ACTIONS else round(min(fz, ceiling), 3)
    conflicts: list[Conflict] = []

    # (1) fuzzy controller vs rule layer
    if action not in ZERO_SPEED_ACTIONS and fz > ceiling + 0.05:
        conflicts.append(Conflict("fuzzy_vs_rules", ["fuzzy", "rules"],
            f"fuzzy controller proposes {fz:.2f} m/s but speed mode '{mode}' (rules {', '.join(prolog['speed_rules'][:2])}) caps it at {ceiling:.2f} m/s",
            "rule ceiling applied (more cautious layer wins)"))
    if action in ZERO_SPEED_ACTIONS and fz > 0.2:
        conflicts.append(Conflict("fuzzy_vs_action", ["fuzzy", "rules"],
            f"fuzzy controller proposes {fz:.2f} m/s but the rules decided '{action}'",
            "speed set to 0 (rule decision wins)"))

    # (2) Bayesian network vs direct camera rule
    cam_in_path = bool(obs.get("camera_person") and obs.get("camera_person_in_path"))
    p_person = posteriors.get("person_in_path", 0.0)
    if cam_in_path and p_person < thresholds["person_in_path"]:
        conflicts.append(Conflict("bn_vs_camera_rule", ["bayesian_network", "rules"],
            f"camera reports a person on the path, but the Bayesian network rates it a probable false positive "
            f"(P(PersonInPath)={p_person:.2f} < {thresholds['person_in_path']})",
            "dangerous hypothesis kept: rule r3 treats the person as present"))

    # (3) camera vs LiDAR and (4) knowledge graph vs Bayesian network - detected by Prolog rules
    for c in prolog.get("conflicts", []):
        if c == "camera_vs_lidar":
            conflicts.append(Conflict(c, ["camera", "lidar"],
                f"camera sees a person on the path, the working LiDAR reports no return "
                f"(P(LidarFault)={posteriors.get('lidar_fault', 0):.2f})",
                "person assumed present (r52 → supervisor confirmation requested)"))
        elif c == "kg_vs_bn_floor":
            conflicts.append(Conflict(c, ["knowledge_graph", "bayesian_network"],
                f"no wet-floor report in the knowledge graph, but P(FloorWet)={posteriors.get('floor_wet', 0):.2f}",
                "floor treated as wet (r17), supervisor asked to confirm (r54)"))

    # (5) household profile vs observation (open-world: the profile says where people usually are,
    #     not where they are now)
    if cam_in_path and "TransitZone" in zone_ctx.get("classes", []):
        conflicts.append(Conflict("ontology_vs_observation", ["ontology", "camera"],
            f"a person is detected on the path in {zone_ctx['zone']}, which the ontology classifies as "
            f"TransitZone (people are not expected to stay there)",
            "observation wins: the household profile is a prior, not a fact about now"))

    # (6) plan vs rule decision
    if plan.get("status") in {"ok", "rerouted", "needs_charge", "charge_first"} and action in {"stop", "wait"}:
        conflicts.append(Conflict("plan_vs_rules", ["planner", "rules"],
            f"the mission plan is valid ({plan['status']}) but the rules decided '{action}'",
            "plan paused until the rule layer allows motion"))

    # (7) risk-aware MDP vs deterministic plan (extension)
    if mdp and plan.get("status") in {"ok", "rerouted"} and mdp["advice"] != "continue" \
            and not any(a.startswith("charge") for a in plan.get("actions", [])):
        risky = mdp["p_direct"] < thresholds.get("mission_success", 0.9)
        conflicts.append(Conflict("plan_vs_mdp", ["planner", "mdp"],
            f"the deterministic plan has no charging stop, but the MDP's optimal policy charges "
            f"({mdp['advice']}); P(complete without charging)={mdp['p_direct']:.2f}",
            "charge-first re-plan requested (r59/r61)" if risky and mdp["advice"] == "charge_first"
            else "plan kept (risk within tolerance); MDP advice shown to the supervisor"))

    for o in prolog.get("rejected_overrides", []):
        conflicts.append(Conflict("override_vetoed", ["supervisor", "rules"],
            f"supervisor override '{o['override']}' contradicts a hard safety rule ({', '.join(o['rules'][:3])})",
            "override rejected; safety rule decision kept and shown to the supervisor"))

    return Decision(action, speed, mode, ceiling, fz, conflicts, list(prolog.get("info_needed", [])))
