"""Phase 8 - MDP extension tests (value iteration, reachability, advice, KG-derived detours)."""

import itertools

import pytest

from robomind.extension import mdp
from robomind.planning.planner import MAX_LEVEL, PlanningState, plan_mission
from robomind.sim.world import Home

MISSION = [{"type": "deliver", "item": "medicine_box", "to": "LIVING", "handover_to": "res_alice"}]


@pytest.fixture(scope="module")
def world():
    return Home()


def pstate(world, **kw):
    base = dict(adjacency={k: sorted(v) for k, v in world.adjacency().items()}, mission=MISSION,
                items={k: v["zone"] for k, v in world.items.items()},
                residents={k: v["zone"] for k, v in world.residents.items()}, nogo=sorted(world.nogo_zones))
    return PlanningState(**{**base, **kw})


def problem(world, **kw):
    return mdp.problem_from_state(pstate(world, **kw), mdp.zone_classes_from_world(world))


def test_detour_probabilities_follow_the_ontology_classes(world):
    d = mdp.detour_probabilities(mdp.zone_classes_from_world(world), wet_zones=["HALL_W"])
    assert d["D_BATH"] == 0.20 and d["BATH"] == 0.25 and d["LIVING"] == 0.25 and d["J1"] == 0.10
    assert d["HALL_W"] == pytest.approx(0.25)        # transit 0.10 + wet 0.15


def test_world_fallback_agrees_with_knowledge_graph_classes(world):
    from robomind.kg.graph import KnowledgeGraph
    from robomind.ontology.reasoner import Situation, reason
    kg = KnowledgeGraph(reason(Situation(battery_pct=80.0)).inferred_owl)
    from_kg = mdp.detour_probabilities(kg.zone_classes())
    from_world = mdp.detour_probabilities(mdp.zone_classes_from_world(world))
    assert {z: from_kg[z] for z in from_world} == from_world


def test_marginal_battery_direct_success_matches_hand_calculation(world):
    """S05: 7 levels, 7 moves; success iff no detour: 0.9*0.9*0.8*0.75*0.8*0.9*0.75 = 0.26244."""
    sol = mdp.solve(problem(world, robot_zone="HALL_W", battery_pct=32))
    assert sol.p_direct == pytest.approx(0.9 ** 3 * 0.8 ** 2 * 0.75 ** 2, abs=1e-9)
    assert sol.advice == "charge_first" and sol.rollout[:2] == ["move DOCK", "charge"]
    assert sol.p_success > 0.99


def test_reachability_equals_brute_force_enumeration_of_detours(world):
    """Enumerate every detour pattern of the deterministic route and compare."""
    prob = problem(world, robot_zone="HALL_W", battery_pct=35)           # level 8: one detour allowed
    route = ["J1", "HALL_E", "D_BATH", "BATH", "D_BATH", "HALL_E", "LIVING"]
    exact = 0.0
    for pattern in itertools.product([0, 1], repeat=len(route)):
        p = 1.0
        for z, det in zip(route, pattern):
            p *= prob.detour[z] if det else 1 - prob.detour[z]
        if len(route) + sum(pattern) <= prob.start_level:
            exact += p
    assert mdp.solve(prob).p_direct == pytest.approx(exact, abs=1e-9)


def test_plan_success_probability_of_pddl_plan(world):
    ps = pstate(world, robot_zone="HALL_W", battery_pct=32)
    prob = mdp.problem_from_state(ps, mdp.zone_classes_from_world(world))
    plan = plan_mission(ps)
    assert mdp.plan_success_probability(plan.actions, prob.detour, prob.start_level) == pytest.approx(
        mdp.solve(prob).p_direct, abs=1e-9)
    charged = plan_mission(pstate(world, robot_zone="HALL_W", battery_pct=32, charge_first=True))
    assert mdp.plan_success_probability(charged.actions, prob.detour, prob.start_level) == pytest.approx(1.0)


def test_ample_battery_means_continue(world):
    sol = mdp.solve(problem(world, robot_zone="HALL_E", battery_pct=85))
    assert sol.advice == "continue" and sol.p_direct == pytest.approx(1.0) and "charge" not in sol.rollout


def test_no_charger_no_charging_and_stranding_is_predicted(world):
    sol = mdp.solve(problem(world, robot_zone="HALL_E", battery_pct=12, charger_ok=False))
    assert sol.p_direct == 0.0 and sol.p_success == 0.0 and "charge" not in sol.rollout
    assert sol.advice == "infeasible"          # not "continue": no policy completes the mission


def test_policy_never_enters_closed_zones(world):
    prob = problem(world, robot_zone="DOCK", battery_pct=95, blocked=["J1"])
    sol = mdp.solve(prob)
    assert not any(a in ("move J1", "move STAIRS") for a in sol.policy.values())


def test_value_iteration_satisfies_bellman_optimality(world):
    prob = problem(world, robot_zone="HALL_W", battery_pct=32)
    st = mdp.mdp_settings()
    V, policy, _ = mdp.value_iteration(prob, st)
    rw, g = st["reward"], st["discount"]
    for s in list(policy)[::25]:
        q = {a: sum(p * (r + g * V[s2]) for p, s2, r in mdp.transitions(prob, s, a, rw))
             for a in mdp.actions(prob, s)}
        assert V[s] == pytest.approx(max(q.values()), abs=1e-6)
        assert q[policy[s]] == pytest.approx(max(q.values()), abs=1e-9)


def test_holding_item_starts_at_the_carry_stage(world):
    tasks, stage = mdp.tasks_from_mission(
        [{"type": "putaway", "item": "laundry_basket", "to": "BATH"}],
        {"laundry_basket": "BEDROOM"}, {}, holding="laundry_basket")
    assert tasks == [("BEDROOM", "BATH")] and stage == 1


def test_advisor_caches_by_situation(world):
    adv = mdp.MDPAdvisor()
    p1 = problem(world, robot_zone="HALL_W", battery_pct=32)
    assert adv.advise(p1) is adv.advise(problem(world, robot_zone="HALL_W", battery_pct=33))  # same level b7
    assert adv.advise(p1) is not adv.advise(problem(world, robot_zone="HALL_W", battery_pct=50))
    assert MAX_LEVEL == 30
