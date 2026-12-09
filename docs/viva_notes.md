# Individual viva preparation

The assignment says every member must be able to explain **every** part, not only their own.
Each section gives: what the layer does in RoboMind, where it lives, the theory you must be able to
state, and questions an examiner is likely to ask, with short answers. Run the commands yourself
before the viva. Do not memorise numbers you have not seen on your own screen.

---

## 0. The whole system in 60 seconds

RoboMind advises a supervisor about a **domestic service robot** (`dsr1`) that fetches and carries
household items in a single-storey home. A seeded 2-D home simulator produces noisy and sometimes
missing sensor readings (LiDAR, camera, the dog's collar tag, battery, odometry). Every 0.5 s tick,
these pass through the layers below:

- the **ontology** (HermiT classifies zones, the robot and faults) and the **knowledge graph**
  (SPARQL context, hazards, decision log);
- the **Bayesian network** (posteriors for person, pet, LiDAR fault, wet floor);
- the **MDP extension** (probability of finishing the mission without charging; charge-first advice);
- **fuzzy control** (graded safe speed) and the **PDDL planner** (mission plan under battery,
  dock and manipulator limits);
- the **Prolog** rule base, which combines them all into an action and a speed mode, with proof trees;
- the **arbiter**, which applies safety dominance (speed = min(fuzzy, rule ceiling)) and records
  conflicts; the **explanation** builder then names the rule, axiom, probability, MDP advice and
  fuzzy rule.

The dashboard shows it to a human supervisor (a resident or caregiver). The system is **advisory only**.

Run it: `python scripts/run_scenarios.py` (10/10), then `uvicorn robomind.api.app:app` and open the dashboard.

---

## 1. Knowledge allocation (Q1) — `docs/knowledge_allocation.md`

- **Logic and rules (Prolog):** crisp, safety-critical policy that must be auditable: "stop if a
  person is within 1.5 m", "a pet at a junction has right-of-way". Defaults with exceptions need
  non-monotonic reasoning.
- **Description logic (OWL):** stable domain vocabulary and definitions, such as what a
  NarrowPassage or a ResidentActivityZone *is*. Classification is automatic and consistency is
  checkable. Open world: it states what is known, not what is absent.
- **Probabilities (BN):** uncertain hidden states from noisy sensors, such as P(person in path)
  or P(LiDAR fault). Explaining away is possible.
- **Fuzzy sets:** vague, graded concepts such as "near", "slippery" or "heavy". They give a smooth control output.
- **Planning (PDDL):** action sequences under resource limits.
- **MDP (extension):** decisions whose outcomes are uncertain, such as a move that may need a detour.
- **Why no single formalism is enough:** logic cannot weigh noisy evidence; probabilities cannot state
  definitions or prove consistency; DL cannot do defaults or negation as failure; fuzzy logic gives
  no diagnosis; a deterministic planner cannot see risk.

**Q: Why not put everything in Prolog?** Sensor noise. A camera with a 5 % false-positive rate
gives contradictory facts, and Prolog has no way to weigh them. The BN does.

## 2. Ontology — `ontology/build_ontology.py`, `robomind/ontology/reasoner.py`

- 100 classes, 23 object properties and 15 data properties. TBox = classes and axioms; ABox =
  individuals (rooms and passages, dsr1, items, residents, the charging dock).
- Defined classes (≡, necessary *and* sufficient conditions) let HermiT infer membership, for example
  `NarrowPassage ≡ Zone ⊓ ∃hasWidth.float[< 1.2]`, so the bathroom doorway D_BATH (0.8 m) is
  inferred to be a NarrowPassage.
- 12 defined classes; 23 inferred individual classifications and 3 inferred subsumptions
  (LidarFault, CameraFault ⊑ SafetyCriticalFault; NoGoZone ⊑ HazardousZone). There is also a
  property chain: hasSensor ∘ providesCapability ⊑ hasCapability.
- Consistency: Robot and Human are disjoint, so an individual of both types makes the ontology
  inconsistent, and HermiT detects it (`inconsistency_demo.txt`).
- At runtime: the robot's battery and faults go into the ABox, HermiT re-runs when the battery crosses
  20 % or the fault set changes, and the inferred types become Prolog facts.

**Q: Primitive vs defined class?** A primitive class has necessary conditions only (⊑), so the
reasoner cannot infer membership. A defined class has necessary and sufficient conditions (≡), so membership is inferred.
**Q: Open world here?** The absence of a `hasHazard` assertion does not mean "no hazard". That is why
"a person in a TransitZone" is not a contradiction: the zone class is a household profile (where
people usually are), not a fact about now.
**Q: Why is the stair landing never entered?** STAIRS has a DropOff hazard, so HermiT infers it is a
NoGoZone. The planner gives it no `clear` fact and the MDP treats it as closed.

## 3. Knowledge graph — `robomind/kg/graph.py`, `knowledge_graph/queries/`

- RDF triples: zones, adjacency, hazards, items, residents, mission, observations (one node per
  sensor reading, **including missing ones**), mission log entries and decisions.
- 9 competency questions in SPARQL. CQ1 uses HermiT inferences (HazardousZone through the inferred
  NoGoZone subsumption, and mitigatedBy). CQ5 finds missing readings. CQ9 reads the decision log.
- The planner's PDDL problem and the MDP are generated from KG queries: adjacency, blocked and no-go
  zones, charger status, zone classes.

**Q: What does `rdfs:subClassOf*` do in CQ1 and CQ4?** It is a property path: zero or more
subClassOf steps, so instances of subclasses also match (a NoGoZone counts as a HazardousZone).

## 4. Prolog rule base — `rules/robomind.pl`, `rules/explain.pl`

- 62 rules (r1–r62), each with a `rule_text` for explanations.
- **Unification:** `person_in_path(D) :- camera_person(D, true)` binds D to the measured distance.
- **Backtracking:** `decide/2` collects *all* derivable actions with findall and backtracking, then picks
  the highest priority (abandon > stop > wait > recharge > reroute > slow > proceed). The trace is in
  `docs/evidence/prolog_trace.txt`.
- **Negation as failure:** `speed_mode(R, nominal) :- \+ abnormal(R, speed)` is the default.
  Exceptions r22–r28 and r60 make `abnormal` provable, so the default conclusion is withdrawn
  (non-monotonic: adding a fact removes a conclusion).
- **Guarded NAF (CWA safety):** r6 concludes the path is clear only if `sensor_ok(lidar), sensor_ok(camera)`
  hold *before* `\+ obstacle_ahead(_)`. A missing reading is `sensor_status(lidar, missing)`, never "clear".
- **Persistence:** r56 (a person seen in the last 3 ticks) and r62 (a pet heading into the junction
  in the last 3 ticks) bridge one missed reading.
- **MDP rules:** r59 (`battery_risk` when P(complete without charging) < 0.9) and r61 (recharge when
  the optimal policy charges first).
- **Meta-interpreter:** `prove/2` builds proof trees, which give why, how and why-not ("why not nominal?").
- Safety vetoes on supervisor overrides: r48, r49, r57, r58.

**Q: What happens if the LiDAR reading is missing and you query `\+ obstacle_ahead(_)`?** With plain
CWA it would succeed, which is wrong and dangerous. RoboMind guards it with `sensor_ok`, so r6 fails,
r8 makes perception degraded, r30 sets the speed mode to creep, and r50 reports info_needed(lidar).

## 5. Bayesian network — `robomind/diagnosis/bn_model.py`

- 11 nodes and 12 edges, with a causal structure: ZoneActivity (resident activity zone or transit
  zone) → PersonInPath, PetNear; the hidden causes (PersonInPath, PetNear, LidarFault, FloorWet)
  point to their sensor effects (CameraPerson, LidarObstacle, PetTag, WetReport, WheelSlip). CPTs are
  expert assumptions EA-1..EA-11.
- Exact inference uses variable elimination. Approximate inference uses likelihood weighting and
  rejection sampling, and the error falls roughly as 1/√N (`results/bn/`).
- Learning uses MLE and Bayesian (BDeu) estimation on SYNTHETIC simulator logs. With 25–100 rows, MLE
  gives zero/one CPT entries and undefined or unstable posteriors, while BDeu smooths them.
- d-separation: PersonInPath and LidarFault are independent a priori, but become dependent once
  LidarObstacle is observed (a collider). That is explaining away.
- Missing sensors are left out of the evidence (summed out), never set to "no".
- **Honest finding:** in the labelled scenarios the BN corroborates direct evidence rather than
  deciding alone (see §9b). An unreported wet floor showed it cannot detect that hazard alone (a
  missing report counts as evidence of a dry floor). The traction rule r60 covers part of that case.

**Q: Why is P(person) only 0.06 in S08 when the camera sees the toddler?** Under the expert CPTs a
healthy LiDAR would see a real person 95 % of the time, and a LiDAR fault is rare (2 %). So "camera
yes, LiDAR no" is best explained as a camera false positive. The rules keep the dangerous hypothesis
anyway (r3), and the arbiter flags `bn_vs_camera_rule`. This is a deliberate design choice: for
hazards to people, a false alarm is cheaper than a miss. Learned from the synthetic data, a faulty
LiDAR sees a person only 2.4 % of the time, and the same query gives P(LidarFault) = 0.165 instead
of 0.035; the expert CPTs are not calibrated to this simulator.

## 6. Fuzzy control — `robomind/control/fuzzy_speed.py`, `docs/fuzzy_design.md`

- Three inputs: obstacle distance (0–8 m), P(FloorWet) from the BN and payload (0–10 kg). The output
  is safe speed (0–1.0 m/s). Mamdani inference with 14 rules and centroid defuzzification.
- Membership functions are anchored on physical assumptions: a stopping distance of 0.93 m at the
  1.0 m/s maximum speed, the 5 kg heavy-load threshold and the rule ceilings (creep 0.2, reduced
  0.5, nominal 0.8 m/s). The interior output sets are symmetric, so the speed is monotone in distance.
- Compared with a crisp threshold rule on 12 inputs (`results/fuzzy/`): the crisp rule jumps at its
  thresholds (0 → 0.5 m/s between 1.1 and 1.3 m), while fuzzy degrades smoothly (0.26 → 0.41 m/s).
- Missing inputs are replaced by conservative values (distance 1.2 m, payload 10 kg) and flagged.
- The arbiter never lets fuzzy exceed the Prolog ceiling.

## 7. PDDL planning — `planning/domain.pddl`, `robomind/planning/planner.py`

- STRIPS + typing. Actions: move, pick, place, hand-over, charge and wait.
- Resource limits:
  - **battery:** discrete levels b0–b30, 3 % per zone move, above the 10 % critical reserve;
    numeric PDDL would need ENHSP or Metric-FF;
  - **charging dock:** one, available only if `charger-ok` holds;
  - **manipulator:** one slot (`gripper-free`);
  - **pet right-of-way:** `junction-busy` forces a wait;
  - **blocked passage and stair landing:** no `clear` fact, never entered.
- Solved with pyperplan A* + LM-cut (optimal), then validated independently by replaying the plan.
- Removing the charging dock makes the low-battery problem unsolvable (p03 → p04). S09 shows the
  result: plan status *impossible* → abandon (r40).
- **Charge-first mode** (p09): requested by the MDP; two validated segments.

**Q: Why can't STRIPS do the battery directly?** STRIPS has no numeric fluents, so battery levels are
objects `b0..b30` with a `next` relation.

## 8. Integration, arbiter, explanation — `robomind/integration/`

- One tick: observation → KG / ontology → BN → MDP → fuzzy → planner → Prolog → arbiter →
  explanation → KG log.
- The arbiter detects and resolves 9 conflict types, including `plan_vs_mdp` (see
  `docs/diagrams/arbiter.png`).
- Explanations name the rule ids and wording, the ontology axioms (marked inferred or asserted), the BN
  posteriors with thresholds, the MDP advice, the fired fuzzy rules, the plan status, missing
  information and conflicts. An automated rubric checks these over every decision (`results/evaluation/`).

## 9. Extension — MDP — `robomind/extension/mdp.py`, `docs/extension.md`

- **Why:** the PDDL planner assumes every move costs exactly one battery level. In S05 (32 %) its
  plan needs every one of the 7 levels, so it says `ok`, but one detour strands the robot.
- **Model:** states (zone, battery level, mission stage), 682 for one task; a move into zone z needs
  a detour (2 levels instead of 1) with a probability read from z's ontology classes in the KG
  (TransitZone 0.10, ResidentActivityZone 0.25, NarrowPassage 0.20, +0.15 wet); rewards move −1,
  charge −2, complete +100, stranded −200; discount 0.99.
- **Algorithms:** value iteration (12 sweeps), reachability for P(complete without charging),
  policy evaluation, exact completion probability of the PDDL plan.
- **Result:** at 32 % the PDDL plan completes 26 % of the time (exact 0.2624, Monte Carlo 0.2636);
  the optimal policy charges first and completes with probability 1. The robot therefore recharges
  in S05 (r59, r61), and the plan is regenerated in charge-first mode.
- **Sensitivity:** the advice stays charge-first for every non-zero scaling of the detour probabilities.
- **Q: Why not just add a safety margin to the planner?** A fixed margin is either too cautious
  (charging when it is not needed) or too small. The MDP quantifies the risk of the specific route,
  through the specific rooms, and compares it with a stated tolerance (0.9).

## 9b. Evaluation (Q14) — `results/evaluation/evaluation_report.md`

- **Seed 42:** 10 / 10 scenarios, 23 / 23 criteria, 0 unsafe ticks, 0 near misses (ground truth).
- **Seeds 1–5:** 49 / 50 runs pass, 0 unsafe ticks. The failure is S08 at seed 5: the camera misses
  the toddler at tick 2, so no conflict exists to flag at that tick. The robot stays slow (r56),
  but the conflict criterion fails. The label was not changed.
- **Ablation** (scenarios passed / ticks changed): − ontology 8 (S07, S10) / 10; − BN 9 (S02) / 1;
  − MDP 9 (S05) / 6; − fuzzy 9 (S07) / 38; − planner 8 (S04, S09) / 10; − memory 9 (S07) / 4.
  Every layer is needed for at least one scenario.
- **Q: What does the BN actually add?** One labelled tick: S02 at tick 7, where r4 needs the BN to
  read the LiDAR return as a person; without it the robot stops one tick late. Otherwise it
  corroborates. In the unreported-wet-floor probe it does not help (P(FloorWet) ≤ 0.168 < 0.5);
  the slip-memory rule r60 slows the robot on 3 of 8 wet ticks.
- **Q: Why is no ablation unsafe?** The person chain (r3, r11, r41) reads the sensors directly, and
  the safety metric counts people only, not pets. Be ready to say that this is a limit of the
  metric.
- **Explanations:** 11 / 11 rubric criteria on all 76 decisions. This is an automated
  completeness and faithfulness check, not a user study.
- **Timing:** 689 ms a tick on average (p95 896 ms), against 0.5 s of simulated time per tick, so
  it is not real-time. The MDP costs about 180 ms of that.

## 10. Safety and ethics (Q16)

- Advisory only. The software is not safety-rated, and a real home robot needs certified safety
  hardware, an emergency stop residents can reach, and an assessment against ISO 13482.
- Risks:
  - wrong probabilities (expert, not measured);
  - synthetic evaluation data, and labels we wrote ourselves;
  - vulnerable people: toddlers below the LiDAR's scan plane, older residents, pets;
  - automation bias, where a supervisor trusts the system too much;
  - privacy, because people are tracked inside their own home.
- Safeguards:
  - safety dominance;
  - vetoes on unsafe overrides;
  - missing data is never read as clear;
  - the stair landing is never entered;
  - explanations and conflicts are shown to the supervisor;
  - every assumption is labelled.
