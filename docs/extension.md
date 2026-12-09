# Assignment extension: Markov decision process (MDP)

## Status

The team confirmed the assigned extension: a **Markov decision process**, for the assigned robot,
a **domestic service robot**. Blocker B2 (extension mapping not in the PDF) is resolved. The
extension is configurable through `config/settings.yaml → extension.selected: mdp`. Setting
`none`, or ablating it with the `mdp` ablation key, runs the core system alone.

| Extension option | Status in RoboMind |
|---|---|
| **Markov decision process** | **implemented**: `robomind/extension/mdp.py`, rules r59/r61, arbiter conflict `plan_vs_mdp` |
| Hidden Markov model | not part of this project (not the assigned extension) |
| Non-monotonic revision | the core system already has defaults and exceptions (r21–r29), supervisor-override revision (r48/r49/r57/r58) and persistence (r56/r62) |
| Explainability | the core system has proof trees (`prove/2`), why / how / why-not, and `explanation.py` |
| Conflict resolution | the core system has `arbiter.py` with its safety-dominance policy |

## Problem the MDP solves

The PDDL planner (constraint C7) is **deterministic**: every zone-to-zone move costs exactly one
battery level (3 %, assumption A11). In a home, moves sometimes need a detour, for example a closed
door, a dog lying in the doorway or a chair pushed into the hallway. A detour costs more energy.

In scenario S05 the robot has 32 % battery (level 7). The deterministic plan to fetch the medicine
box and bring it to Alice needs exactly 7 moves. The planner therefore reports `ok`. The battery is
above the 20 % reserve, so the ontology does not classify the robot as `LowBatteryRobot`, and no
core rule asks for charging. Yet the plan has no slack: a single detour anywhere on the route
strands the robot below its 10 % critical reserve.

The MDP models these uncertain move outcomes and answers the question the deterministic layers
cannot: **go now, or charge first?**

## Model (`robomind/extension/mdp.py`)

- **States:** (zone, battery level ℓ ∈ 0…30, mission stage k), plus the terminal states DONE and
  STRANDED. An even stage means "go to pick the item of task k/2"; an odd stage means "carry it to
  its target". This gives 682 non-terminal states for a one-task mission.
- **Actions:**
  - `move z′` to an adjacent zone that is neither blocked (BlockedPassage) nor a NoGoZone
    (the stair landing);
  - `pick` / `deliver` in the right zone;
  - `charge` at an operational dock (ℓ → 30).
- **Transitions:** a move into z′ costs 1 level with probability 1 − p(z′), or 2 levels with
  probability p(z′). A level below 0 means STRANDED.
- **Detour probabilities (EA-12)** come from the *ontology classes of each zone in the knowledge
  graph*, so the extension reuses inferred knowledge instead of hard-coding the map:
  - TransitZone 0.10;
  - ResidentActivityZone 0.25;
  - NarrowPassage 0.20;
  - plus 0.15 when the KG records a reported WetFloor hazard in the zone.

  A test checks that the KG-derived values equal those computed from `config/home.yaml`.
- **Rewards (EA-13):** move −1, charge −2, mission complete +100, stranded −200; discount 0.99.

## Algorithms

- **Value iteration** (Bellman optimality backup) gives the optimal policy π* and value V*. It
  converges in 12 sweeps to a residual below 10⁻⁹ (`results/mdp/convergence.png`). A test checks
  that the solution satisfies the Bellman optimality equation.
- **P_direct**, the maximal probability of completing the mission *without charging*, comes from
  undiscounted reachability value iteration with the charge action removed. A test checks it
  against brute-force enumeration of all detour patterns.
- **P(π* completes)** comes from policy evaluation of reachability.
- **P(PDDL plan completes)** is the exact level distribution when the deterministic plan is
  executed open-loop under the detour model. A Monte Carlo check with 20 000 episodes agrees within
  the 3σ sampling bound.

## Integration (every tick, `robomind/integration/pipeline.py`)

1. The pipeline builds the MDP from the **same** `PlanningState` the PDDL planner uses: map, items,
   residents, blocked and no-go zones, charger status, and the mission stage from the simulator's
   delivered and holding state. It solves the MDP, with results cached by situation signature.
2. The pipeline asserts the Prolog facts `prob(mission_success, P_direct)` and
   `mdp_policy(Advice)`, where Advice is `charge_first`, `charge_en_route`, `continue`, or
   `infeasible` when no policy can complete the mission (P(π* completes) = 0).
3. **r59:** `battery_risk` holds when P_direct < 0.90 (guideline G5).
4. **r61:** `recharge` when `battery_risk` holds and the MDP policy is `charge_first`, unless the
   plan is impossible. A safety stop (r41), a pet's right-of-way (r42) or abandon (r40) still take
   priority.
5. Under the same condition, the planner re-plans in **charge-first mode**: two validated PDDL
   segments, drive to the dock and charge to full, then do the mission. The plan status is
   `charge_first`. The rule layer and the plan therefore agree.
6. The arbiter reports `plan_vs_mdp` when the deterministic plan has no charging stop but π*
   charges. It either requests the charge-first re-plan or, if the risk is within tolerance
   (P_direct ≥ 0.90), keeps the plan and shows the advice to the supervisor.
7. The explanation adds the line "MDP (extension): P(complete without charging)=…, optimal policy
   advice …, first action …".

## Results (`results/mdp/mdp_report.md`)

| Starting battery (S05 mission) | PDDL status | P(PDDL plan completes) | P(π* completes) | MDP advice |
|---|---|---|---|---|
| 30 % (b6) | needs_charge | 1.000 | 1.000 | charge_first |
| **32 % (b7) = S05** | **ok** | **0.262** | **1.000** | **charge_first → re-plan, r61 recharge** |
| 34 % (b8) | ok | 0.656 | 1.000 | charge_first → re-plan |
| 38 % (b9) | ok | 0.901 | 1.000 | charge_first, but P ≥ 0.90: plan kept, `plan_vs_mdp` shown |
| 40 % (b10) | ok | 0.983 | 0.992 | continue |
| ≥ 46 % | ok | 1.000 | 1.000 | continue |

- **The core finding:** in the band of 32–36 % battery the deterministic planner says `ok`, but
  its plan completes only 26–66 % of the time under the detour model. The MDP turns this into an
  explicit, quantified charge-first recommendation.
- **The ablation confirms it:** with the MDP switched off, S05 proceeds without charging
  (`tests/test_pipeline.py::test_without_the_mdp_the_marginal_battery_risk_is_missed`).
- **Sensitivity (32 %):** P_direct falls from 1.0 with no detours to 0.74, 0.53, 0.26, 0.12 and
  0.05 as the EA-12 detour probabilities are scaled by ×0.25, ×0.5, ×1, ×1.5 and ×2. The advice
  is charge-first for every non-zero scaling. The recommendation therefore does not depend on the
  exact detour values; it depends only on detours being possible at all.
- **Other scenarios:** in all other scenarios at tick 0 the MDP agrees with the core system. It
  advises `continue`, except in S09 (charger out of service, 12 %), where no policy can complete the
  mission and the advice is `infeasible`, matching the planner's `impossible`.
- **A defect found while writing the report:** the first version reported `continue` in S09 with
  P = 0, because the advice was read only from the most likely rollout, which contains no `charge`.
  The advice is now `infeasible` whenever P(π* completes) = 0, and `tests/test_mdp.py` checks it.

## Limitations

- The detour probabilities and rewards are stated expert assumptions (EA-12, EA-13), not learned
  from real household data. The sensitivity table shows how the advice depends on them.
- Moves are the only stochastic element. Pick, deliver and charge always succeed, and the time a
  wait takes is not modelled.
- The MDP decides at zone level. Collision avoidance and speed stay with the rule, fuzzy and
  arbiter layers, which always take priority (safety dominance).
- The state space grows linearly in the number of tasks (2T stages). This is fine for household
  missions of a few items; a large multi-item mission would need a factored or approximate method.
