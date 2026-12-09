"""Assignment extension: Markov decision process for risk-aware mission decisions.

Problem. The PDDL planner is deterministic: every zone-to-zone move costs exactly one battery
level. In a home, moves sometimes need a detour (a closed door, a pet lying in the doorway, a moved
chair), which costs more energy. A plan that "just fits" the battery budget (S05) then strands the
robot below its critical reserve with high probability. The MDP models these uncertain move
outcomes and answers: should the robot go now, or charge first?

Model (all parameters: config/settings.yaml -> mdp, expert assumptions EA-12 and EA-13).
  State   (zone, battery level l, mission stage k), plus the terminal states DONE and STRANDED.
          Levels use the planner's scale (one level = 3 %, level 0 = the 10 % critical reserve).
          Stage k: even = going to pick the item of task k//2; odd = carrying it to its target;
          k = 2T = mission complete.
  Actions move(z') to an adjacent zone that is neither blocked nor a no-go zone;
          pick / deliver when in the right zone; charge at an operational dock (l -> MAX).
  Transitions  move: l -> l-1 with prob 1-p_detour(z'), l -> l-2 with p_detour(z');
          a level below 0 means STRANDED (terminal).
          p_detour(z') comes from the ontology classes of z' in the knowledge graph:
          NarrowPassage 0.20, ResidentActivityZone 0.25, otherwise (transit) 0.10, plus 0.15 when
          the zone has a reported WetFloor hazard.
  Rewards  move -1, charge -2, mission complete +100, stranded -200; discount 0.99.

Solved by value iteration (Bellman optimality backup) -> optimal policy pi* and value V*.
Also computed:
  P_direct   maximal probability of completing the mission WITHOUT charging (undiscounted
             reachability value iteration with the charge action removed);
  P_success  probability that pi* completes the mission (policy evaluation of reachability);
  P_plan     probability that a fixed deterministic (PDDL) action sequence completes, given the
             same detour model.
Advice: 'charge_first' if the most-likely rollout of pi* charges before any pick/deliver,
'charge_en_route' if it charges later in the mission, 'infeasible' if no policy can complete the
mission (P_success = 0, e.g. charger out of service), otherwise 'continue'. The pipeline asserts prob(mission_success, P_direct) and mdp_policy(Advice)
for rules r59/r61, and replans in charge-first mode when advised.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from robomind import config
from robomind.planning.planner import MAX_LEVEL, battery_level

DONE, STRANDED = ("DONE",), ("STRANDED",)


@dataclass
class MDPProblem:
    adjacency: dict[str, list[str]]
    detour: dict[str, float]                 # zone -> P(detour) when moving INTO the zone
    tasks: list[tuple[str, str]]             # (pick zone, target zone) per remaining task
    start_zone: str
    start_level: int
    start_stage: int = 0                     # 1 when the robot already holds the first item
    charger_zone: str = "DOCK"
    charger_ok: bool = True
    closed: set[str] = field(default_factory=set)   # blocked + no-go zones

    @property
    def final_stage(self) -> int:
        return 2 * len(self.tasks)


@dataclass
class MDPSolution:
    V: dict
    policy: dict
    p_direct: float
    p_success: float
    advice: str
    rollout: list[str]
    iterations: int
    start: tuple
    v_start: float

    def to_dict(self) -> dict:
        return {"p_direct": round(self.p_direct, 4), "p_success": round(self.p_success, 4),
                "advice": self.advice, "rollout": self.rollout, "iterations": self.iterations,
                "v_start": round(self.v_start, 3), "first_action": self.policy.get(self.start)}


def mdp_settings() -> dict:
    return config.load_settings()["mdp"]


def detour_probabilities(zone_classes: dict[str, list[str]], wet_zones=(), settings: dict | None = None
                         ) -> dict[str, float]:
    """p_detour per zone from its (asserted + inferred) ontology classes."""
    p = (settings or mdp_settings())["detour_prob"]
    out = {}
    for z, classes in zone_classes.items():
        base = p["transit"]
        if "ResidentActivityZone" in classes:
            base = max(base, p["activity"])
        if "NarrowPassage" in classes:
            base = max(base, p["narrow"])
        if z in set(wet_zones):
            base += p["wet_extra"]
        out[z] = round(min(base, 0.95), 4)
    return out


def zone_classes_from_world(world) -> dict[str, list[str]]:
    """The same classification the ontology infers (A1, A9), computed from config/home.yaml.
    Used when the knowledge graph is not available (unit tests, ablation); a test checks that both
    sources agree."""
    out = {}
    for z, spec in world.zones.items():
        cls = [spec.kind, "ResidentActivityZone" if spec.resident_activity else "TransitZone"]
        if spec.width_m < 1.2:
            cls.append("NarrowPassage")
        out[z] = cls
    return out


def tasks_from_mission(mission: list[dict], items: dict[str, str], residents: dict[str, str],
                       delivered=(), holding: str | None = None) -> tuple[list[tuple[str, str]], int]:
    """Remaining (pick zone, target zone) tasks and the starting stage."""
    tasks, stage = [], 0
    for t in mission:
        if t["item"] in delivered:
            continue
        target = residents[t["handover_to"]] if t["type"] == "deliver" else t["to"]
        tasks.append((items.get(t["item"], ""), target))
        if holding == t["item"] and len(tasks) == 1:
            stage = 1
    return tasks, stage


# ------------------------------------------------------------------ model
def actions(prob: MDPProblem, s: tuple, allow_charge: bool = True) -> list[str]:
    if s in (DONE, STRANDED):
        return []
    z, lvl, k = s
    acts = [f"move {n}" for n in prob.adjacency.get(z, []) if n not in prob.closed]
    if k % 2 == 0 and z == prob.tasks[k // 2][0]:
        acts.append("pick")
    if k % 2 == 1 and z == prob.tasks[k // 2][1]:
        acts.append("deliver")
    if allow_charge and prob.charger_ok and z == prob.charger_zone and lvl < MAX_LEVEL:
        acts.append("charge")
    return acts


def transitions(prob: MDPProblem, s: tuple, a: str, rw: dict) -> list[tuple[float, tuple, float]]:
    """[(probability, next state, reward)]."""
    z, lvl, k = s
    if a == "pick":
        return [(1.0, (z, lvl, k + 1), 0.0)]
    if a == "deliver":
        nxt = k + 1
        return [(1.0, DONE, rw["complete"])] if nxt == prob.final_stage else [(1.0, (z, lvl, nxt), 0.0)]
    if a == "charge":
        return [(1.0, (z, MAX_LEVEL, k), rw["charge"])]
    to = a.split()[1]
    pd = prob.detour.get(to, 0.0)
    out = []
    for p, cost in ((1.0 - pd, 1), (pd, 2)):
        if p <= 0:
            continue
        nl = lvl - cost
        out.append((p, STRANDED, rw["move"] + rw["stranded"]) if nl < 0 else (p, (to, nl, k), rw["move"]))
    return out


def states(prob: MDPProblem) -> list[tuple]:
    return [(z, lvl, k) for z in prob.adjacency for lvl in range(MAX_LEVEL + 1) for k in range(prob.final_stage)]


# ------------------------------------------------------------------ solvers
def value_iteration(prob: MDPProblem, settings: dict | None = None, tol: float = 1e-9, max_iter: int = 10000,
                    history: list | None = None):
    st = settings or mdp_settings()
    rw, gamma = st["reward"], st["discount"]
    S = states(prob)
    V = {s: 0.0 for s in S}
    V[DONE] = V[STRANDED] = 0.0
    it = 0
    for it in range(1, max_iter + 1):
        delta = 0.0
        for s in S:
            acts = actions(prob, s)
            if not acts:
                continue
            best = max(sum(p * (r + gamma * V[s2]) for p, s2, r in transitions(prob, s, a, rw)) for a in acts)
            delta = max(delta, abs(best - V[s]))
            V[s] = best
        if history is not None:
            history.append(delta)
        if delta < tol:
            break
    policy = {}
    for s in S:
        acts = actions(prob, s)
        if acts:
            policy[s] = max(acts, key=lambda a: sum(p * (r + gamma * V[s2]) for p, s2, r in transitions(prob, s, a, rw)))
    return V, policy, it


def reachability(prob: MDPProblem, policy: dict | None = None, allow_charge: bool = True,
                 tol: float = 1e-12, max_iter: int = 10000) -> dict:
    """P(reach DONE). policy=None -> maximise over actions; otherwise evaluate the given policy."""
    rw = {"move": 0.0, "charge": 0.0, "complete": 0.0, "stranded": 0.0}
    S = states(prob)
    P = {s: 0.0 for s in S}
    P[DONE], P[STRANDED] = 1.0, 0.0
    for _ in range(max_iter):
        delta = 0.0
        for s in S:
            if policy is None:
                acts = actions(prob, s, allow_charge)
            else:
                acts = [policy[s]] if s in policy and (allow_charge or policy[s] != "charge") else []
            if not acts:
                continue
            best = max(sum(p * P[s2] for p, s2, _ in transitions(prob, s, a, rw)) for a in acts)
            delta = max(delta, abs(best - P[s]))
            P[s] = best
        if delta < tol:
            break
    return P


def most_likely_rollout(prob: MDPProblem, policy: dict, start: tuple, settings: dict, limit: int = 200) -> list[str]:
    rw = settings["reward"]
    s, out = start, []
    for _ in range(limit):
        if s in (DONE, STRANDED) or s not in policy:
            break
        a = policy[s]
        out.append(a)
        s = max(transitions(prob, s, a, rw), key=lambda t: t[0])[1]
    if s == STRANDED:
        out.append("STRANDED")
    return out


def solve(prob: MDPProblem, settings: dict | None = None) -> MDPSolution:
    st = settings or mdp_settings()
    start = (prob.start_zone, prob.start_level, prob.start_stage)
    if prob.final_stage == 0 or prob.start_stage >= prob.final_stage:
        return MDPSolution({}, {}, 1.0, 1.0, "continue", [], 0, start, 0.0)
    V, policy, it = value_iteration(prob, st)
    p_direct = reachability(prob, allow_charge=False)[start]
    p_success = reachability(prob, policy=policy)[start]
    rollout = most_likely_rollout(prob, policy, start, st)
    advice = "infeasible" if p_success <= 0.0 else advice_from(rollout)
    return MDPSolution(V, policy, p_direct, p_success, advice, rollout, it, start, V.get(start, 0.0))


def advice_from(rollout: list[str]) -> str:
    """charge_first: pi* charges before any pick/deliver; charge_en_route: it charges later in the
    mission; continue: the most-likely rollout never charges."""
    if "charge" not in rollout:
        return "continue"
    progress = [i for i, a in enumerate(rollout) if a in ("pick", "deliver")]
    return "charge_first" if not progress or rollout.index("charge") < progress[0] else "charge_en_route"


def plan_success_probability(actions_: list[str], detour: dict[str, float], start_level: int) -> float:
    """P(a fixed PDDL action sequence completes): each move into z costs 1 level, or 2 with
    p_detour(z); a charge resets to MAX. Exact distribution over levels (no sampling)."""
    dist = {start_level: 1.0}
    for a in actions_:
        parts = a.split()
        if parts[0] == "charge":
            dist = {MAX_LEVEL: sum(dist.values())}
        elif parts[0] == "move":
            to = parts[3].upper()
            pd = detour.get(to, 0.0)
            nxt: dict[int, float] = {}
            for lvl, p in dist.items():
                for q, cost in ((1 - pd, 1), (pd, 2)):
                    if lvl - cost >= 0 and q > 0:
                        nxt[lvl - cost] = nxt.get(lvl - cost, 0.0) + p * q
            dist = nxt
    return float(sum(dist.values()))


# ------------------------------------------------------------------ problem from planning state
def problem_from_state(ps, zone_classes: dict[str, list[str]], wet_zones=(), settings: dict | None = None
                       ) -> MDPProblem:
    """Build the MDP from the same PlanningState the PDDL planner uses (shared knowledge)."""
    tasks, stage = tasks_from_mission(ps.mission, ps.items, ps.residents, ps.delivered, ps.holding)
    return MDPProblem(
        adjacency={k: list(v) for k, v in ps.adjacency.items()},
        detour=detour_probabilities(zone_classes, wet_zones, settings),
        tasks=tasks, start_zone=ps.robot_zone, start_level=battery_level(ps.battery_pct),
        start_stage=stage, charger_zone=ps.charger_zone, charger_ok=ps.charger_ok,
        closed=set(ps.blocked) | set(ps.nogo))


class MDPAdvisor:
    """Caches solutions by the situation signature (the MDP only changes when the map, the
    hazards, the charger, the mission stage or the battery level change)."""

    def __init__(self, settings: dict | None = None):
        self.settings = settings or mdp_settings()
        self._cache: dict[str, MDPSolution] = {}

    @staticmethod
    def signature(prob: MDPProblem) -> str:
        return repr((sorted(prob.closed), sorted(prob.detour.items()), prob.tasks, prob.start_zone,
                     prob.start_level, prob.start_stage, prob.charger_ok, prob.charger_zone))

    def advise(self, prob: MDPProblem) -> MDPSolution:
        key = self.signature(prob)
        if key not in self._cache:
            self._cache[key] = solve(prob, self.settings)
        return self._cache[key]


def threshold() -> float:
    return float(config.load_settings()["bn_thresholds"]["mission_success"])
