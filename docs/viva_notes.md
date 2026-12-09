# Individual viva preparation

The assignment says every member must be able to explain **every** part, not only their own.
Each section gives: what the layer does in RoboMind, where it lives, the theory you must be able to
state, and questions an examiner is likely to ask, with short answers. Run the commands yourself
before the viva. Do not memorise numbers you have not seen on your own screen.

---

## 0. The whole system in 60 seconds

A seeded 2-D warehouse simulator produces noisy and sometimes missing sensor readings. Every
0.5 s tick, these pass through the layers below:

- the **ontology** (HermiT classifies zones, the robot and faults) and the **knowledge graph**
  (SPARQL context, hazards, decision log);
- the **Bayesian network** (posteriors) and the **HMM** (person belief over time);
- **fuzzy control** (graded safe speed) and the **PDDL planner** (mission plan under battery,
  charger and cargo limits);
- the **Prolog** rule base, which combines them all into an action and a speed mode, with proof trees;
- the **arbiter**, which applies safety dominance (speed = min(fuzzy, rule ceiling)) and records
  conflicts; the **explanation** builder then names the rule, axiom, probability and fuzzy rule.

The dashboard shows it to a human supervisor. The system is **advisory only**.

Run it: `python scripts/run_scenarios.py` (10/10), then `uvicorn robomind.api.app:app` and open the dashboard.

---

## 1. Knowledge allocation (Q1) — `docs/knowledge_allocation.md`

- **Logic and rules (Prolog):** crisp, safety-critical policy that must be auditable: "stop if a
  person is within 2 m". Defaults with exceptions need non-monotonic reasoning.
- **Description logic (OWL):** stable domain vocabulary and definitions, such as what a NarrowAisle *is*.
  Classification is automatic and consistency is checkable. Open world: it states what is known,
  not what is absent.
- **Probabilities (BN, HMM):** uncertain hidden states from noisy sensors, such as P(person in path)
  or P(LiDAR fault). Explaining away is possible.
- **Fuzzy sets:** vague, graded concepts such as "near", "slippery" or "heavy". They give a smooth control output.
- **Why no single formalism is enough:** logic cannot weigh noisy evidence; probabilities cannot state
  definitions or prove consistency; DL cannot do defaults or negation as failure; fuzzy logic gives
  no diagnosis.

**Q: Why not put everything in Prolog?** Sensor noise. A camera with a 3 % false-positive rate
gives contradictory facts, and Prolog has no way to weigh them. The BN does.

## 2. Ontology — `ontology/build_ontology.py`, `robomind/ontology/reasoner.py`

- 86 classes, 22 object properties and 15 data properties. TBox = classes and axioms; ABox = individuals (zones, amr1, items).
- Defined classes (≡, necessary *and* sufficient conditions) let HermiT infer membership, for example
  `NarrowAisle ≡ Aisle ⊓ ∃hasWidth.float[< 1.5]`, so A2 (1.2 m) is inferred to be a NarrowAisle.
- 20 inferred individual classifications and 2 inferred subsumptions (LidarFault ⊑
  SafetyCriticalFault). There is also a property chain: hasSensor ∘ providesCapability ⊑ hasCapability.
- Consistency: Robot and Human are disjoint, so an individual of both types makes the ontology
  inconsistent, and HermiT detects it (`inconsistency_demo.txt`).
- At runtime: the robot's battery and faults go into the ABox, HermiT re-runs when the battery crosses
  20 % or the fault set changes, and the inferred types become Prolog facts.

**Q: Primitive vs defined class?** A primitive class has necessary conditions only (⊑), so the
reasoner cannot infer membership. A defined class has necessary and sufficient conditions (≡), so membership is inferred.
**Q: Open world here?** The absence of a `hasHazard` assertion does not mean "no hazard". That is why
"a person in a VehicleOnlyZone" is not a contradiction: the zone class is a site rule, not a fact about now.

## 3. Knowledge graph — `robomind/kg/graph.py`, `knowledge_graph/queries/`

- RDF triples: zones, adjacency, hazards, items, mission, observations (one node per sensor reading,
  **including missing ones**), mission log entries and decisions.
- 9 competency questions in SPARQL. CQ1 uses HermiT inferences (HazardousZone and mitigatedBy).
  CQ5 finds missing readings. CQ9 reads the decision log.
- The planner's PDDL problem is generated from KG queries: adjacency, blocked zones and charger status.

**Q: What does `rdfs:subClassOf*` do in CQ4?** It is a property path: zero or more subClassOf steps,
so instances of subclasses also match.

## 4. Prolog rule base — `rules/robomind.pl`, `rules/explain.pl`

- 60 rules (r1–r60), each with a `rule_text` for explanations.
- **Unification:** `person_in_path(D) :- camera_person(D, true)` binds D to the measured distance.
- **Backtracking:** `decide/2` collects *all* derivable actions with findall and backtracking, then picks
  the highest priority (abandon > stop > wait > recharge > reroute > slow > proceed). The trace is in
  `docs/evidence/prolog_trace.txt`.
- **Negation as failure:** `speed_mode(R, nominal) :- \+ abnormal(R, speed)` is the default.
  Exceptions r22–r28 and r60 make `abnormal` provable, so the default conclusion is withdrawn
  (non-monotonic: adding a fact removes a conclusion).
- **Guarded NAF (CWA safety):** r6 concludes the path is clear only if `sensor_ok(lidar), sensor_ok(camera)`
  hold *before* `\+ obstacle_ahead(_)`. A missing reading is `sensor_status(lidar, missing)`, never "clear".
- **Meta-interpreter:** `prove/2` builds proof trees, which give why, how and why-not ("why not nominal?").
- Safety vetoes on supervisor overrides: r48, r49, r57, r58.

**Q: What happens if the LiDAR reading is missing and you query `\+ obstacle_ahead(_)`?** With plain
CWA it would succeed, which is wrong and dangerous. RoboMind guards it with `sensor_ok`, so r6 fails,
r8 makes perception degraded, r30 sets the speed mode to creep, and r50 reports info_needed(lidar).

## 5. Bayesian network — `robomind/diagnosis/bn_model.py`

- 11 nodes and 12 edges, with a causal structure: hidden causes (PersonInPath, ForkliftNear, LidarFault,
  FloorWet) point to their sensor effects. CPTs are expert assumptions EA-1..EA-11.
- Exact inference uses variable elimination. Approximate inference uses likelihood weighting and
  rejection sampling, and the error falls roughly as 1/√N (`results/bn/`).
- Learning uses MLE and Bayesian (BDeu) estimation on SYNTHETIC simulator logs. With 25–100 rows, MLE
  gives zero/one CPT entries and unstable posteriors, while BDeu smooths them.
- d-separation: PersonInPath and LidarFault are independent a priori, but become dependent once
  LidarObstacle is observed (a collider). That is explaining away.
- Missing sensors are left out of the evidence (summed out), never set to "no".
- **Honest finding:** in the 10 labelled scenarios, removing the BN changes no label. Its posteriors agree
  with direct-evidence rules (S02, S03, S10), so it corroborates rather than decides. An unreported
  wet floor showed it cannot detect that hazard alone (a missing report counts as evidence of a dry
  floor). The traction rule r60 was added for that case.

**Q: Why is P(person) only 0.02 in S08 when the camera sees someone?** Under the expert CPTs a healthy
LiDAR would see a real person 95 % of the time, and a LiDAR fault is rare (2 %). So "camera yes, LiDAR no"
is best explained as a camera false positive. The rules keep the dangerous hypothesis anyway (r3), and the
arbiter flags `bn_vs_camera_rule`. This is a deliberate design choice: for hazards to people, a false
alarm is cheaper than a miss.

## 6. Fuzzy control — `robomind/control/fuzzy_speed.py`, `docs/fuzzy_design.md`

- Three inputs: obstacle distance (m), P(FloorWet) from the BN and payload (kg). The output is safe speed
  (m/s). Mamdani inference with 14 rules and centroid defuzzification.
- Membership functions are anchored on physical assumptions: a stopping distance of 1.26 m at 1.2 m/s,
  the 70 kg heavy-load threshold and a speed ceiling of 1.5 m/s. The interior sets are symmetric, which
  fixed a non-monotonic dip found by a test.
- Compared with a crisp threshold rule on 12 inputs (`results/fuzzy/`): the crisp rule jumps at its
  thresholds, while fuzzy degrades smoothly.
- Missing inputs are replaced by conservative values and flagged.
- The arbiter never lets fuzzy exceed the Prolog ceiling.

## 7. PDDL planning — `planning/domain.pddl`, `robomind/planning/planner.py`

- STRIPS + typing. Actions: move, pick, place, hand-over, charge and wait.
- Resource limits:
  - **battery:** discrete levels, 5 % per zone move, above a 10 % reserve; numeric PDDL would need
    ENHSP or Metric-FF;
  - **charger:** one, available only if `charger-ok` holds;
  - **cargo:** one slot (`gripper-free`);
  - **forklift right-of-way:** `junction-busy` forces a wait.
- Solved with pyperplan A* + LM-cut (optimal), then validated independently by replaying the plan.
- Removing the charger makes the low-battery problem unsolvable. S09 shows the result: plan status
  *impossible* → abandon (r40).

**Q: Why can't STRIPS do the battery directly?** STRIPS has no numeric fluents, so battery levels are
objects `b0..b18` with a `next` relation.

## 8. Integration, arbiter, explanation — `robomind/integration/`

- One tick: observation → KG / ontology → BN → HMM → fuzzy → planner → Prolog → arbiter → explanation → KG log.
- The arbiter detects and resolves 8 conflict types (see `docs/diagrams/arbiter.png`).
- Explanations name the rule ids and wording, the ontology axioms (marked inferred or asserted), the BN
  posteriors with thresholds, the fired fuzzy rules, the plan status, missing information and conflicts.
  An automated rubric checks these over every decision (`results/evaluation/`).

## 9. Extension — HMM — `robomind/extension/`, `docs/extension.md`

- A 2-state HMM over (camera, LiDAR) symbols. It uses forward filtering online, plus smoothing and Viterbi.
- It is learned by supervised MLE and by Baum–Welch; the two agree within about 0.02.
- Effect: it raises the flag rate on ticks where a person is present but the camera is silent from 0.80 to 0.89.
  The cost is onset lag and more false flags.
- **Mapping caveat:** the roll-number → extension mapping is unconfirmed (blocker B2).

## 9b. Evaluation (Q14) — `results/evaluation/evaluation_report.md`

- **Seed 42:** 10 / 10 scenarios, 23 / 23 criteria, 0 unsafe ticks, 0 near misses.
  Safety is judged on simulator ground truth.
- **Seeds 1–5:** 49 / 50 runs pass, with 0 unsafe ticks in all of them. The failure is S08 with
  seed 5:
  - the camera misses the worker at tick 2, so no conflict is flagged at that tick, because the
    arbiter checks one tick at a time;
  - the robot is still slow at 0.8 m/s through r56.

  *Be ready to say why we did not tune the system to pass this case.*
- **Ablation:**
  - without ontology classes, S07 and S10 fail;
  - without the planner status, S04 and S09 fail;
  - without fuzzy control, all labels still pass but 31 ticks change (no graded speed);
  - without the HMM and memory together, there is a near miss at S08 tick 5;
  - without the BN, **no labelled decision changes**. The BN corroborates; it does not decide.
    This is our honest negative result.
- **Unreported wet-floor probe:** P(FloorWet) stays at most 0.16, because a missing report is
  evidence against a wet floor (EA-9). r60 slows the robot on 3 of the 5 wet ticks.
- **Rubric:** 76 / 76 decisions meet E1–E10. This checks completeness, and it is not a user study.

## 10. Safety and ethics (Q16)

- Advisory only. The software is not safety-rated, and a real AMR needs a certified safety PLC,
  safety-rated scanners, an emergency stop and an assessment against ISO 3691-4.
- Risks:
  - wrong probabilities (expert, not measured);
  - synthetic evaluation data;
  - automation bias, where a supervisor trusts the system too much;
  - privacy, because people are tracked.
- Safeguards:
  - safety dominance;
  - vetoes on unsafe overrides;
  - missing data is never read as clear;
  - explanations and conflicts are shown to the supervisor;
  - every assumption is labelled.
