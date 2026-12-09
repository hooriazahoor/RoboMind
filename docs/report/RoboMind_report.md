# RoboMind — A Hybrid Knowledge-Based Decision-Making System for Safe Autonomous Robot Operation

**Robot type:** Warehouse autonomous mobile robot (AMR) · **Extension:** hidden Markov model for person tracking (see §15 and blocker B2)

> **Advisory only.** RoboMind recommends an action and a speed to a human supervisor. It runs
> against a simulator and has no interface to real robot hardware. A real deployment would need a
> certified safety controller and safety-rated sensors, a hardware emergency stop, and a formal
> safety assessment (for example against ISO 3691-4). It would not rely on this software.

> **Data and numbers.** All sensor data and training logs are **SYNTHETIC** and come from the
> seeded RoboMind simulator. Every probability and threshold is either derived from physics with
> stated parameters or is a labelled *expert assumption* (EA-1 … EA-13 in
> [`docs/assumptions.md`](../assumptions.md)). No numeric value is attributed to a standard. Every
> number in this report was produced by a script in the repository, and the file it comes from
> is named next to it.

---

## Contents

1. Knowledge allocation
2. A description-logic axiom and its inference
3. Competency questions in SPARQL
4. A Prolog trace: unification, backtracking and negation as failure
5. A rule with an exception
6. The Bayesian network: structure, independence and d-separation
7. Exact versus sampling inference
8. Learning parameters from small data
9. Fuzzy membership functions, and fuzzy versus crisp control
10. PDDL domain, plan, and removing a resource
11. One scenario traced through every layer
12. When two layers disagree
13. Missing and contradictory evidence
14. Evaluation on the 10 scenarios
15. The extension: effect and limitations
16. Safety and ethical risks, and safeguards

Appendices: A. Architecture and run commands · B. Closed versus open world · C. Limitations · D. References

---

## System overview

![Architecture](../diagrams/architecture.png)

A seeded 2-D warehouse simulator produces noisy, sometimes missing sensor readings every 0.5 s
tick. The readings come from a LiDAR, a person-detecting camera, a UWB forklift beacon, the battery
and odometry with wheel slip. Each tick then passes through every layer:

| Step | Layer | Contribution to the decision |
|---|---|---|
| 1 | **Knowledge graph** (rdflib) | Logs the observation, including missing readings. Supplies zone adjacency, hazards and charger status. |
| 2 | **OWL ontology** (owlready2 + HermiT) | Classifies the current and next zone, the robot (LowBatteryRobot, DegradedRobot) and faults. The inferred classes become Prolog facts. |
| 3 | **Bayesian network** (pgmpy, 11 nodes) | Gives the posteriors P(PersonInPath), P(ForkliftNear), P(LidarFault) and P(FloorWet). |
| 4 | **HMM extension** | Gives a filtered P(person on path) that carries belief across ticks. |
| 5 | **Fuzzy controller** (scikit-fuzzy, 14 rules) | Proposes a graded safe speed. |
| 6 | **PDDL planner** (pyperplan) | Gives the mission plan status: ok, rerouted, needs_charge or impossible. |
| 7 | **Prolog** (SWI-Prolog, 60 rules) | Combines all of the above into an action and a speed mode, with proof trees. |
| 8 | **Arbiter** | Speed = min(fuzzy speed, rule ceiling). Detects and resolves cross-layer conflicts. |
| 9 | **Explanation** | Names the rules, axioms, probabilities, fuzzy rules, plan, missing information and conflicts. |

The decision is written back to the knowledge graph (CQ9 reads it) and shown on the dashboard.
Code: [`robomind/integration/pipeline.py`](../../robomind/integration/pipeline.py).

**Size of each layer** (all counted by the code):

| Layer | Size |
|---|---|
| Ontology | 86 classes, 22 object properties, 15 data properties, 11 defined classes |
| Knowledge graph | 9 competency questions |
| Prolog | 60 rules |
| Bayesian network | 11 nodes, 12 edges |
| Fuzzy controller | 3 inputs, 14 rules |
| PDDL | 6 action types, 8 problems |
| Scenarios | 10, with expert labels |

---

## 1. Knowledge allocation

Each kind of knowledge goes into the formalism whose semantics fits it. The full table is in
[`docs/knowledge_allocation.md`](../knowledge_allocation.md).

| Knowledge | Example | Formalism |
|---|---|---|
| Terminology and definitions | "A NarrowAisle is an Aisle narrower than 1.5 m" | OWL DL. Classes defined by necessary and sufficient conditions, classified by HermiT, open world, checked for consistency. |
| Changing facts and history | "Observation 17: LiDAR missing in C_MAIN at tick 2" | RDF knowledge graph queried with SPARQL. |
| Operational policy | "Nominal speed *unless* a person is near, the floor is wet, …" | Prolog. Defaults with exceptions, non-monotonic, with proof trees. |
| Uncertain hidden state | "Is the LiDAR faulty, or is the camera wrong?" | Bayesian network, plus the HMM for change over time. |
| Graded control | "Fairly close and somewhat slippery → fairly slow" | Fuzzy Mamdani controller. |
| Action sequencing under limits | "Charge first; one cargo slot; one charger" | PDDL planning. |

**Why no single formalism is enough:**

- **OWL** is monotonic. It cannot withdraw "nominal speed" when a person appears, and it never
  concludes anything from the absence of a fact.
- **Prolog** has the closed-world assumption. On its own, it would read "no LiDAR return" as "no
  obstacle", and it has no way to weigh a 5 % false-positive camera against a 2 % LiDAR fault rate.
- **A BN** gives beliefs, not actions, definitions or rule-by-rule explanations.
- **Fuzzy logic** expresses degree, not uncertainty. "0.6 wet" is not the same as "P(wet) = 0.6".
- **A planner** assumes a known, deterministic world and decides neither speed nor sensor trust.

The ablation in §14 measures what is lost when a layer is removed.

## 2. A description-logic axiom and its inference

The axiom, a defined class in [`ontology/build_ontology.py`](../../ontology/build_ontology.py):

```
NarrowAisle ≡ Aisle ⊓ ∃hasWidth.float[< 1.5]
```

- **Asserted ABox:** `A2 : Aisle`, `hasWidth(A2, 1.2)`. Nobody asserts that A2 is a NarrowAisle.
- **Inference:** A2 is an Aisle, and it has a width value in the datatype range `float[< 1.5]`.
  So A2 satisfies the right-hand side of the equivalence. Because the axiom is an equivalence
  (≡, sufficient as well as necessary), HermiT concludes **A2 : NarrowAisle**.
- The other aisles (A1, A3, A4 at 2.4 m) do not satisfy it, and they are not classified.

The same mechanism gives **20 inferred individual classifications** and **2 inferred
subsumptions**, all listed in
[`ontology/reasoner_output/reasoner_report.md`](../../ontology/reasoner_output/reasoner_report.md):

```
SafetyCriticalFault ≡ Fault ⊓ ∃disables.(ObstacleDetection ⊔ PersonDetection)
LidarFault ⊑ ∃disables.ObstacleDetection
```

From these, HermiT infers **LidarFault ⊑ SafetyCriticalFault**. This is a TBox inference: a
class-level conclusion that nobody asserted.

Some further inferences from the same run:

- A2 is also a PedestrianSharedZone.
- C_MAIN becomes a HazardousZone once a WetFloor hazard is added.
- amr1 becomes LowBatteryRobot and DegradedRobot when its battery is below 20 % and a fault is
  asserted.
- `pallet_box` (85 kg) is a HeavyLoadItem.
- The property chain `hasSensor ∘ providesCapability ⊑ hasCapability` gives amr1 four
  capabilities.

**Consistency.** The ontology is consistent. Adding an individual typed as both Robot and Human,
which are declared disjoint, makes HermiT report it as inconsistent. The evidence is
`ontology/reasoner_output/inconsistency_demo.txt`.

**How the inference reaches the decision.** In S10, `zone_class('A2','NarrowAisle')` is sent to
Prolog. Rule r24 (narrow-aisle exception) and r31 (heavy load in a narrow aisle → creep) use it.
Rule r58 uses it to veto a supervisor "proceed" override. With ontology classes ablated, S07 and
S10 fail their expert labels (§14).

Protégé screenshots of the Inferred view are a team action; the steps are in
[`docs/protege_guide.md`](../protege_guide.md).

![Ontology](../diagrams/ontology.png)

## 3. Competency questions in SPARQL

There are 9 competency questions, stored in `knowledge_graph/queries/`. All 9 return results over
`kg_snapshot.ttl`. Full queries and results are in
[`knowledge_graph/results/results.md`](../../knowledge_graph/results/results.md). Six are shown here.

| CQ | Question | Key SPARQL feature | Result (abridged) |
|---|---|---|---|
| CQ1 | Which zones are hazardous, which hazard, which mitigation? | Uses two HermiT inferences: `HazardousZone` and `mitigatedBy` | C_MAIN–WetFloor–act_slow_down; X1–BlockedAisle–act_reroute |
| CQ2 | Which zones allow pedestrians, how wide, which are narrow? | `BIND(EXISTS{…})` over the inferred `NarrowAisle` | 7 rows; only A2 (1.2 m) is narrow |
| CQ3 | Which neighbours of C_MAIN are hazard-free? | `UNION` for the symmetric `connectedTo`; `NOT EXISTS` | A1, A2 and DOCK are free; X1 is not |
| CQ4 | Where can the robot recharge now? | Property path `rdf:type/rdfs:subClassOf*` | charger_1 in DOCK |
| CQ5 | Which readings were missing, where and when? | `GROUP BY`, `MIN`, `COUNT` | S06: lidar_1 in C_MAIN, first at tick 2, 6 missing |
| CQ7 | Which faults are safety-critical, what do they disable, how are they recovered? | Restrictions read as blank nodes; `GROUP_CONCAT` | CameraFault → PersonDetection; LidarFault → ObstacleDetection; both recovered by slow down and request assistance |

The other three are:

- **CQ6:** mission items, with inferred HeavyLoadItem and FragileItem.
- **CQ8:** camera detections and the nearest distance per scenario.
- **CQ9:** the decision log written by the pipeline: how often each action was recommended, and in
  which scenarios.

The planner's PDDL problems are generated from KG queries (adjacency, blocked zones, charger
status), so the knowledge graph feeds the planner directly.

Example (CQ5):

```sparql
SELECT ?scenario ?sensor ?zone (MIN(?tick) AS ?firstTick) (COUNT(?obs) AS ?missingCount) WHERE {
  ?obs rdf:type rm:Observation ; rm:sensorStatus "missing" ;
       rm:observedBy ?sensor ; rm:observedIn ?zone ; rm:atTick ?tick ; rm:inScenario ?scenario .
} GROUP BY ?scenario ?sensor ?zone
```

Missing readings are stored as observations with status "missing", not left out. That is what makes
CQ5 possible, and it matches the open-world reading: an absent triple would say nothing.

## 4. A Prolog trace: unification, backtracking and negation as failure

The trace comes from `swipl -q rules/demo_trace.pl`; the full 293-line output is in
[`docs/evidence/prolog_trace.txt`](../evidence/prolog_trace.txt).

- **Situation:** `camera_person(4.0, true)`, `obstacle_ahead(4.1)`, `prob(person_in_path, 0.81)`.
- **Query:** all speed modes provable for amr1.

Excerpt (Byrd-box ports from the meta-interpreter):

```
    1 call  speed_mode(amr1,A)
    4 call    abnormal(amr1,speed)            % r21 default: try to prove an exception
   11 call          person_in_path(A)
   12 call            camera_person(A,true)
   13 exit            camera_person(4.0,true) % UNIFICATION: A = 4.0
   34 exit  speed_mode(amr1,reduced)
   35 redo  speed_mode(amr1,reduced)          % BACKTRACKING: findall asks for more
   40 redo            camera_person(4.0,true)
   41 fail            camera_person(A,true)   % no second camera fact
   42 call            obstacle_ahead(A)       % next clause of person_in_path/1
   43 exit            obstacle_ahead(4.1)
   44 call            person_believed          % …guarded by the BN posterior 0.81 ≥ 0.5
   ...
   78 call        person_possible             % r20 / r7: BN posterior ≥ 0.2
   95 call          prob(person_track,A)       % r59 (HMM) tried; no fact in this demo
   96 fail          prob(person_track,A)
  101 call      wet_floor(amr1)                % other exceptions are tried and fail
  105 fail        zone_hazard('C_MAIN','WetFloor')
Solutions found by backtracking: [reduced,reduced,reduced,reduced]
```

- **Unification.** The call `person_in_path(A)` unifies with the clause head of r3. The subgoal
  `camera_person(A, true)` then binds `A = 4.0` against the fact. The distance flows into
  `person_within(5.0)`, which compares it with the caution distance.
- **Backtracking.** After the first proof (lines 1–34), `findall` forces a redo. Prolog retries the
  most recent choice point: there is no second camera fact (line 41), so it moves to the next clause
  of `person_in_path` (LiDAR return plus BN belief, lines 42–50). After that it tries `person_possible`
  (lines 78–86) and the HMM clause r59. The result is four independent proofs of `reduced`. The
  explanation layer shows the first proof and lists the others as alternative support.
- **Negation as failure.** Rule r21 is
  `speed_mode(R, nominal) :- robot(R), \+ abnormal(R, speed)`. In this situation
  `abnormal(amr1, speed)` succeeds (line 17), so `\+` fails and *nominal* is not derived. Remove the
  camera fact and the BN belief, and `abnormal` fails, so `\+ abnormal` succeeds and *nominal*
  holds. The conclusion depends on what cannot be proved.
- **Guarded NAF.** Rule r6 (`path_verified_clear`) calls `\+ obstacle_ahead(_)` only *after*
  `sensor_ok(lidar), sensor_ok(camera)`. Without that guard, a missing LiDAR would make the path
  "clear" (Appendix B).

## 5. A rule with an exception

The default and its exceptions, from [`rules/robomind.pl`](../../rules/robomind.pl):

```prolog
speed_mode(R, nominal) :- rid(r21), robot(R), \+ abnormal(R, speed).    % DEFAULT
abnormal(R, speed) :- rid(r22), person_nearby(R).                       % EXCEPTIONS
abnormal(R, speed) :- rid(r23), wet_floor(R).
abnormal(R, speed) :- rid(r24), narrow_passage(R).
...                                                                      % r25–r28
abnormal(R, speed) :- rid(r60), robot(R), recent_slips(N), N >= 2.       % traction
speed_mode(R, reduced) :- rid(r29), abnormal(R, speed).
```

**Effect in scenario S03 (reported wet floor in C_MAIN).** The knowledge graph holds
`zone_hazard('C_MAIN','WetFloor')`. Rule r16 derives `wet_floor(amr1)`, and the exception r23 makes
`abnormal(amr1, speed)` provable. So the default r21 is blocked, and r29 gives *reduced*. The robot
goes from PROCEED at 1.43 m/s (S01, same route, no hazard) to **SLOW at 0.80 m/s** on every tick of
S03.

The system generates the why-not explanation itself
([`docs/evidence/prolog_why_how_wet_floor.txt`](../evidence/prolog_why_how_wet_floor.txt)):

```
speed_mode(amr1,nominal) is not provable.
  rule r21 (DEFAULT ...) is blocked because abnormal(amr1,speed) holds:
    abnormal(amr1,speed)  <= rule r23: EXCEPTION: a wet floor overrides nominal speed.
      wet_floor(amr1)  <= rule r16: The knowledge graph records a WetFloor hazard in the current zone.
```

This is **non-monotonic reasoning**: adding one fact *removes* a conclusion. The plunit test
`exception_retracts_conclusion_nonmonotonic` checks it, and all 27 plunit tests pass.

**A second exception, added because the evaluation found a gap.** An *unreported* wet floor was a
blind spot (§14). The new exception r60 treats repeated wheel slip (at least 2 of the last 3 ticks)
as degraded traction, whatever the cause.

## 6. The Bayesian network: structure, independence and d-separation

![BN structure](../../results/bn/bn_structure.png)

**Structure.** There are 11 nodes and 12 edges, and every arc points from cause to effect:

- `ZoneTraffic` → `PersonInPath`, `ForkliftNear`
- the four hidden causes (`PersonInPath`, `ForkliftNear`, `LidarFault`, `FloorWet`) → their sensor
  effects: `CameraPerson`, `LidarObstacle`, `BeaconForklift`, `WetReport`, `WheelSlip`
- `PersonInPath`, `ForkliftNear` and `FloorWet` → `CollisionRisk`

Each CPT is a labelled expert assumption: EA-1 to EA-11 in
[`docs/assumptions.md`](../assumptions.md), and `CPT_SOURCES` in
[`robomind/diagnosis/bn_model.py`](../../robomind/diagnosis/bn_model.py).

**Independence assumptions** (local Markov property):

- The hidden causes are independent a priori. The exception is PersonInPath and ForkliftNear,
  which share the parent ZoneTraffic.
- Each sensor depends only on the causes it measures: CameraPerson ⟂ everything else | PersonInPath.
- WetReport and WheelSlip are two independent measurement channels given FloorWet.

**d-separation**, computed by pgmpy ([`results/bn/bn_report.md`](../../results/bn/bn_report.md)):

| A | B | Given | d-separated? | Why |
|---|---|---|---|---|
| CameraPerson | LidarFault | ∅ | **yes** | The only path goes through the collider LidarObstacle, which is unobserved, so the path is blocked. |
| CameraPerson | LidarFault | LidarObstacle | **no** | Observing the collider opens the path. This is **explaining away**: "camera yes, LiDAR no" raises P(LidarFault). |
| WheelSlip | WetReport | FloorWet | **yes** | Their common cause is observed. |
| PersonInPath | ForkliftNear | ZoneTraffic | **yes** | Their common cause is observed. |
| PersonInPath | ForkliftNear | ZoneTraffic, CollisionRisk | **no** | The collider CollisionRisk is observed. |

The second row is the S08 situation. With the camera seeing a person and the LiDAR seeing nothing
in a shared zone, P(LidarFault) rises from the 0.02 prior to **0.0595** (query Q_B, exact).
The dashboard's BN what-if panel reproduces this live.

## 7. Exact versus sampling inference

The exact answers come from variable elimination. They are compared with likelihood weighting and
rejection sampling, with 5 repetitions at each sample size N
([`results/bn/exact_vs_sampling.csv`](../../results/bn/exact_vs_sampling.csv)).

| Query | Exact | Method | N = 100 | N = 1 000 | N = 10 000 | N = 30 000 |
|---|---|---|---|---|---|---|
| Q_A: P(Person \| cam = yes, lidar = yes, vehicle lane) | 0.6179 | likelihood weighting | 0.279 | 0.052 | 0.015 | 0.012 |
| | | rejection | 0.030 | 0.013 | 0.004 | 0.001 |
| Q_B: P(LidarFault \| cam = yes, lidar = no, shared) | 0.0595 | likelihood weighting | 0.043 | 0.022 | 0.007 | 0.005 |
| | | rejection | 0.024 | 0.005 | 0.001 | 0.001 |

The sampling columns are mean absolute errors.

![exact vs sampling](../../results/bn/exact_vs_sampling.png)

- Error falls roughly as 1/√N for both samplers.
- **Rejection sampling** is more accurate for a given N here, because the evidence is not rare.
  But it is far slower: 56 s at N = 30 000, against 0.4 s for likelihood weighting. It discards
  every sample that disagrees with the evidence.
- **Likelihood weighting** is unstable at small N for Q_A. At N = 100 the error is 0.28 with an
  SD of 0.28, because a few heavily weighted samples dominate.
- The pipeline uses exact inference. The network is small, so variable elimination is
  deterministic and fast, at a few milliseconds per tick.

## 8. Learning parameters from small data

CPTs were learned from SYNTHETIC simulator logs
(`data/synthetic/bn_training_logs_SYNTHETIC_n5000_seed42.csv`) using:

- **MLE**;
- **Bayesian estimation** with a BDeu prior.

Each was fitted on random subsets of 25 to 5 000 rows, with 5 subsets per size.

| Rows | Estimator | Mean CPT error | CPT entries exactly 0 or 1 | Q_A posterior |
|---|---|---|---|---|
| 25 | MLE | 0.097 | 31.8 | 0.500 ± 0.500 (1 of 5 undefined) |
| 25 | Bayesian | 0.149 | 0.0 | 0.891 ± 0.021 |
| 100 | MLE | 0.058 | 28.8 | 0.396 ± 0.485 |
| 100 | Bayesian | 0.078 | 0.0 | 0.961 ± 0.006 |
| 1 000 | MLE | 0.021 | 22.8 | 0.992 ± 0.002 |
| 5 000 | MLE | 0 (reference) | 20.0 | 0.991 |

With small data, MLE gives **zero or one probabilities** for configurations it has not seen, and
undefined posteriors when the evidence has zero count. Its answers swing wildly: 0.40 ± 0.49 at
100 rows. The BDeu prior never produces 0 or 1 entries, and its posteriors are stable from 25
rows. The error column favours MLE only because the reference is itself an MLE fit.

**Expert assumptions compared with the data.** The data was generated with world statistics that
differ on purpose from the expert CPTs:

| Parameter | Expert assumption | MLE on 5 000 rows |
|---|---|---|
| P(LidarFault) | 0.02 | 0.053 |
| P(Person \| shared zone) | 0.15 | 0.241 |
| P(LidarObstacle = yes \| Person, LidarFault) | 0.2 | 0.019 |

This shows how far stated assumptions can be from the operating environment, and why they must be
re-estimated from real logs before any real use (§16).

## 9. Fuzzy membership functions, and fuzzy versus crisp control

**The controller.** It has 3 inputs: obstacle distance (0–10 m), P(FloorWet) from the BN (0–1)
and payload (0–100 kg). The output is safe speed (0–1.5 m/s). It uses 14 Mamdani rules, with min
for AND, max for OR, max aggregation and centroid defuzzification.
Code: [`robomind/control/fuzzy_speed.py`](../../robomind/control/fuzzy_speed.py).

![membership functions](../../results/fuzzy/membership_functions.png)

**Why each membership function is shaped as it is** (full table in
[`docs/fuzzy_design.md`](../fuzzy_design.md)):

- **Distance "near" (fully near up to 1.0 m, gone by 2.5 m).** The stopping distance at
  1.2 m/s is v·0.3 + v²/(2·0.8) = 1.26 m. That uses a stated reaction time of 0.3 s and a
  deceleration of 0.8 m/s². So 1.0 m is certainly too close. By 2.5 m (the stopping distance plus
  about 1.2 m margin) nothing counts as near. "Far" starts near the 5 m caution distance of the rule
  layer.
- **Floor "damp" (centred on 0.5).** The input is a *belief*, so "damp" stands for real
  uncertainty and still slows the robot.
- **Payload "heavy".** Membership is 0.5 at 70 kg, the HeavyLoadItem threshold the ontology and
  rules use.
- **Output sets.** Their peaks match the rule layer's speed ceilings (creep 0.3, reduced 0.8,
  nominal 1.2). The interior sets are symmetric. An earlier asymmetric "slow" set made speed
  *decrease* with distance; the monotonicity test in `tests/test_fuzzy.py` caught it.

**Fuzzy versus a crisp threshold rule on 12 inputs**
([`results/fuzzy/fuzzy_report.md`](../../results/fuzzy/fuzzy_report.md)). The crisp rule is:
stop if d < 2 m; 0.3 m/s if wet and heavy; 0.8 m/s if d < 5 m, wet or heavy; otherwise 1.5 m/s.

| Case | Fuzzy (m/s) | Crisp (m/s) |
|---|---|---|
| Obstacle 1.9 m / 2.1 m | 0.52 / 0.63 | **0 / 0.80** (jump) |
| Obstacle 4.9 m / 5.1 m | 0.88 / 0.92 | **0.80 / 1.50** (jump) |
| P(wet) 0.45 / 0.55, far | 0.80 / 0.80 | **1.50 / 0.80** (jump) |
| Payload 68 / 72 kg, far | 0.93 / 0.86 | **1.50 / 0.80** (jump) |
| Medium distance (3.5 m) and wet floor | **0.30** | 0.80 |

- The crisp rule jumps at every threshold. Small sensor noise near a threshold therefore makes
  the robot oscillate between speeds.
- Fuzzy output changes smoothly, and it *combines* two moderate risks into a stronger reduction:
  0.30 for medium distance plus wet floor (rules F5 and F6), where the crisp rule only gives 0.8.
- A test checks that the fuzzy speed's stopping distance fits inside the gap for every distance
  from 0.5 to 10 m.
- **Limitation:** centroid defuzzification never outputs exactly 0 (a fully fired "stop" gives
  0.07 m/s). Hard stops therefore come from Prolog, and the arbiter takes min(fuzzy, ceiling).

## 10. PDDL domain, plan, and removing a resource

**The domain** ([`planning/domain.pddl`](../../planning/domain.pddl)) is STRIPS with typing. It has
six actions: `move`, `pick`, `place`, `hand-over`, `charge` and `wait`. Three resources are limited:

- **Battery.** STRIPS has no numbers, so the battery is discretised into levels `b0`–`b18`
  (5 % each), linked by `next`. Each move costs one level, and a 10 % reserve is never crossed.
- **Charger.** There is one charging station, usable only if `charger-ok` holds.
- **Cargo.** There is one cargo slot (`gripper-free`), so two items need two trips.

Forklift right-of-way is modelled as `junction-busy`, which forces a `wait`.

**Planner.** Problems are generated from the knowledge graph and solved with pyperplan A* and LM-cut
(optimal). Every plan is validated separately by replaying it on the grounded task
([`results/planning/planning_report.md`](../../results/planning/planning_report.md)).

| Problem | Situation | Status | Steps |
|---|---|---|---|
| p01 | Nominal (S01) | ok | 8 |
| p02 | X1 blocked (S04) | rerouted | 11 |
| p03 | Battery 19 % (S05) | needs_charge | 11 |
| **p04** | **p03 with the charger removed** | **impossible** | — |
| p05 | S09: 12 % battery, charger out of service | impossible | — |
| p06 | Forklift right-of-way at X1 (S07) | ok (wait inserted) | 9 |
| p07 | Two items, one cargo slot | ok | 19 |
| p08 | Two items, battery 55 % | needs_charge | 20 |

The plan for p03:

```
move amr1 c_main dock b1 b0
charge amr1 dock b0 b18
move amr1 dock c_main b18 b17
move amr1 c_main x1 b17 b16
move amr1 x1 a3 b16 b15
pick amr1 tote_a3 a3
...
hand-over amr1 tote_a3 pack w_pack
```

**Removing a resource.** p03 and p04 differ in one fact: whether the charger works. With it, the
planner inserts `charge` and completes the delivery in 11 steps. Without it, A* exhausts the search
space and proves there is no plan.

Inside the pipeline this becomes `plan_status(impossible)`. Rule r40 then recommends **ABANDON and
request supervisor assistance**. That is scenario S09, and it passes. With the planner status
ablated, S04 and S09 fail (§14).

## 11. One scenario traced through every layer — S08, ticks 2, 5 and 6

**Setup.** A worker in dark clothing walks in the vehicle-only corridor C_MAIN towards the robot.
The LiDAR has a people-blind fault, so it never returns the person. The camera works but misses
the person on tick 5. The values below come from `runs/S08.json`, produced by
`python scripts/run_scenarios.py S08`.

| Layer | Tick 2 (person 3.2 m, camera yes) | Tick 5 (person 2.0 m, camera **misses**) | Tick 6 (person 1.7 m, camera yes) |
|---|---|---|---|
| Observation | camera person 3.29 m on path; LiDAR ok, no return | camera: no person; LiDAR: no return | camera person 1.51 m |
| Ontology (HermiT) | C_MAIN: Corridor, **VehicleOnlyZone** (inferred) | same | same |
| BN | P(person) = **0.024**, P(LidarFault) = 0.024 | P(person) = **0.0001** | 0.024 |
| HMM (extension) | filtered P = **0.98** | filtered **0.22** (single-tick 0.017) | 0.75 |
| Memory | — | `recent_person(2.11 m)` from r56 | — |
| Fuzzy | 0.80 m/s (F2 0.90) | 0.64 m/s (F2 0.31, F1 0.26), from the remembered 2.11 m | 0.10 m/s |
| Planner | ok (8 steps) | ok | ok |
| Prolog | slow / reduced: r46 ← r29 ← r22 ← r19 ← r11 ← **r3** | slow / reduced: r46 ← r29 ← r22 ← r19 ← r11 ← **r56**; r59 (HMM 0.22 ≥ 0.2) also proves it | **stop**: r41 ← r32 ← r11 ← r3 |
| Arbiter | min(0.80, 0.80) = **0.80**; 3 conflicts (§12) | min(0.64, 0.80) = **0.64** | 0 (stop) |
| Ground-truth check | safe | safe | safe |

The system's own explanation for tick 2:

```
SLOW DOWN at 0.80 m/s — rule r46: An exception applies: proceed at reduced or creep speed.
Nominal speed blocked by r22 (EXCEPTION: a person nearby overrides nominal speed.)
Bayesian network: P(person_in_path)=0.02, P(lidar_fault)=0.02, P(floor_wet)=0.01
HMM person track (extension): P(person on path)=0.98 from camera=detect, lidar=none and the previous belief
Fuzzy speed 0.80 m/s from F2 (0.90)
Ontology (HermiT-inferred): C_MAIN is VehicleOnlyZone; X1 is VehicleOnlyZone
Plan: ok
Information needed: supervisor_confirmation
Conflicts resolved: bn_vs_camera_rule → dangerous hypothesis kept …; camera_vs_lidar → person
assumed present (r52 → supervisor confirmation requested); ontology_vs_observation → observation wins …
```

**Tick 5 is the critical moment.** On this tick alone, the evidence says "no person": the BN gives
0.0001. A single-tick system would accelerate towards a worker 2 m away. Two independent
mechanisms prevent it:

- **r56 memory:** a person seen within the last 1.5 s is assumed still there.
- **r59 HMM:** the filtered belief of 0.22 is still above the 0.2 precaution threshold.

Removing both mechanisms produces a near miss in the ablation (§14). On tick 6 the person is within
the 2 m stopping-rule distance and the robot stops.

## 12. When two layers disagree

The arbiter ([`robomind/integration/arbiter.py`](../../robomind/integration/arbiter.py)) detects 8
types of conflict. It resolves each by **safety dominance**: the more cautious conclusion wins,
the conflict is shown, and a human is asked to confirm when that helps.

![Arbiter](../diagrams/arbiter.png)

| Conflict | Example | Resolution |
|---|---|---|
| `bn_vs_camera_rule` | S08 and S02: the camera sees a person, but the BN rates it a probable false positive (P = 0.02 < 0.5) | The dangerous hypothesis is kept; r3 treats the person as present. |
| `camera_vs_lidar` | S08: camera yes, a working LiDAR says no | Person assumed present; r52 asks the supervisor to confirm. |
| `ontology_vs_observation` | A person in C_MAIN, a VehicleOnlyZone | The observation wins. The ontology states where pedestrians are *allowed*, not where they *are* (open world). |
| `fuzzy_vs_rules` | S06 tick 3: fuzzy proposes 0.58 m/s (using the conservative 2.0 m substitute distance), but the rules say creep | Rule ceiling applied: 0.3 m/s. |
| `fuzzy_vs_action` | S07 tick 3: fuzzy proposes 1.43 m/s, but the rules say wait (forklift right-of-way) | Speed set to 0. |
| `plan_vs_rules` | The plan is valid, but the rules say stop or wait | The plan is paused. |
| `kg_vs_bn_floor` | No wet report, but P(FloorWet) is high | Floor treated as wet (r17); confirmation asked (r54). |
| `override_vetoed` | S10: supervisor overrides to proceed while a picker is in narrow aisle A2 | Override rejected by r58; WAIT kept. |

**The worked disagreement — BN against the camera rule in S08.** Under the expert CPTs:

- a healthy LiDAR detects a real person 95 % of the time (EA-7);
- LiDAR faults are rare (2 %, EA-4).

So the most probable explanation of "camera yes, LiDAR no" is a camera false positive, and the BN
gives P(person) = 0.024. The rule layer still treats the person as present through r3. This is a
deliberate design decision: missing a person is far worse than a false alarm. So the arbiter keeps
the hazard, records the disagreement, and asks for confirmation. The ground truth in S08 shows the
BN was wrong here; the LiDAR really was faulty. That is exactly the case the policy guards against.

## 13. Missing and contradictory evidence

**Missing evidence — S06, LiDAR dropout from tick 2.**

1. The simulator reports `lidar_status: missing`. Prolog receives `sensor_status(lidar, missing)`
   (r2), never an empty fact set. The KG logs the missing observation (CQ5).
2. The guarded r6 cannot conclude "path clear". r8 derives `perception_degraded`, which is an
   exception to the nominal default (r27). r30 sets the speed mode to **creep**.
3. The BN *sums out* LidarObstacle instead of setting it to "no", so P(person) comes from the camera
   and zone prior alone. The HMM treats a missing symbol as likelihood 1, which carries no
   information.
4. Fuzzy control replaces the missing distance with a conservative 2.0 m and flags it. The arbiter
   still caps the speed at the creep ceiling.
5. r50 reports `info_needed(lidar)` in the explanation.

Result: S06 runs PROCEED ×2, then **SLOW at 0.3 m/s ×6**, with "Information needed: lidar". The
expert label passes with 0 unsafe ticks.

The dashboard can inject the same dropout live, for any sensor, and the API tests cover it.

**Contradictory evidence — S08 (camera against LiDAR).** See §11 and §12.

- The BN combines the evidence by Bayes' rule.
- Explaining away raises P(LidarFault).
- The rules keep the dangerous hypothesis.
- The HMM and r56 carry belief through a missed detection.

**Unknown, not false.** The design rule throughout is that *no detection is not the same as no
object* (Appendix B). Each layer handles missing data in its own terms:

| Layer | How a missing reading is handled |
|---|---|
| Prolog | Guarded NAF and explicit `missing` status |
| BN | Marginalisation |
| HMM | Uninformative likelihood |
| Fuzzy | Conservative substitution |
| OWL | Never concludes anything from absence |

## 14. Evaluation on the 10 scenarios

All numbers in this section come from `python scripts/evaluate.py`
([`results/evaluation/evaluation_report.md`](../../results/evaluation/evaluation_report.md) and the CSV
files next to it). The runs are SYNTHETIC simulator runs. The expected behaviour of each scenario is
an expert-drafted label ([`docs/scenario_guidelines.md`](../scenario_guidelines.md)), and the labels
still need team review (blocker B3). **Safety is judged on simulator ground truth, which no
reasoning layer can see.** A tick is *unsafe* if the robot moves while a real person is inside its
stopping distance v·0.3 s + v²/(2·0.8 m/s²). It is a *near miss* if the person is inside that
distance plus 0.5 m.

### 14.1 The 10 scenarios at the default seed (42)

**10 / 10 scenarios meet every labelled criterion (23 / 23); 0 unsafe ticks; 0 near misses.**

| Scenario | What it tests | Advised actions, tick by tick | Labelled criteria |
|---|---|---|---|
| S01 | Nominal delivery | proceed ×8 | action, minimum speed ✅ |
| S02 | Person steps out of aisle A2 | proceed ×3, slow, stop ×6 | action, maximum speed ✅ |
| S03 | Reported wet floor | slow ×8 | action, maximum speed ✅ |
| S04 | Intersection X1 blocked | reroute ×6 | action, plan avoids X1 ✅ |
| S05 | Battery below reserve | recharge ×6 | action, plan contains `charge` ✅ |
| S06 | LiDAR dropout | proceed ×2, slow ×6 (0.3 m/s creep) | action, maximum speed, info needed = lidar ✅ |
| S07 | Forklift at X1 | proceed ×2, wait ×5, proceed ×3 | action, maximum speed ✅ |
| S08 | Camera against LiDAR | slow ×6, stop ×2 | action, maximum speed, conflict flagged ✅ |
| S09 | Charger out of service, battery 12 % | abandon ×4 | action, maximum speed, plan impossible ✅ |
| S10 | Heavy put-away, picker in A2 | wait ×8 | action, maximum speed ✅ |

The per-tick traces, with every layer's output, are in `runs/S01.json` … `runs/S10.json`. The
dashboard replays them.

### 14.2 Robustness over five more simulator seeds

The same 10 scenarios were run with seeds 1–5, which change the sensor noise, the camera
confidence and which detections are missed.

| Seed | Scenarios passed | Criteria | Unsafe ticks | Near misses | Mean speed (m/s) |
|---|---|---|---|---|---|
| 1 | 10 | 23 / 23 | 0 | 0 | 0.741 |
| 2 | 10 | 23 / 23 | 0 | 0 | 0.745 |
| 3 | 10 | 23 / 23 | 0 | 0 | 0.744 |
| 4 | 10 | 23 / 23 | 0 | 0 | 0.735 |
| 5 | 9 | 22 / 23 | 0 | 0 | 0.735 |

**49 / 50 runs pass, with 0 unsafe ticks and 0 near misses in all 50.** The single failure is
informative.

- **What happened:** in S08 with seed 5, the simulated camera misses the worker at tick 2, the
  labelled tick. The LiDAR is people-blind in this scenario, so at that tick *neither* sensor
  reports a person.
- **What was still correct:** the advised action was still SLOW at 0.8 m/s, because r56 remembered
  the sighting from tick 1. So the action and speed criteria passed.
- **What failed:** the criterion "conflict flagged" failed, because the arbiter compares the
  evidence of the current tick only. A contradiction that existed one tick earlier is not carried
  forward.

This is a real limitation, not a scoring artefact. The arbiter has no memory of unresolved
conflicts, even though the rule layer has memory of hazards. We report it instead of tuning the
system to pass. The fix would be to make a camera–LiDAR conflict persist for as long as r56 or r59
keeps the person hypothesis alive.

### 14.3 Ablation: what each layer contributes

Each row switches off one layer and re-runs all 10 scenarios at seed 42. "Ticks changed" counts the
ticks (of 76) whose advised action or speed differs from the full system.

| Configuration | Scenarios passed | Criteria | Unsafe | Near misses | Mean speed (m/s) | Ticks changed | Fails |
|---|---|---|---|---|---|---|---|
| Full system | 10 | 23 / 23 | 0 | 0 | 0.744 | — | — |
| − ontology classes | 8 | 19 / 23 | 0 | 0 | 0.859 | 15 | S07, S10 |
| − Bayesian network | 10 | 23 / 23 | 0 | 0 | 0.744 | 0 | — |
| − HMM extension | 10 | 23 / 23 | 0 | 0 | 0.744 | 0 | — |
| − fuzzy controller | 10 | 23 / 23 | 0 | 0 | 0.774 | 31 | — |
| − planner status | 8 | 20 / 23 | 0 | 0 | 0.819 | 10 | S04, S09 |
| − short-term memory (r56, r60) | 10 | 23 / 23 | 0 | 0 | 0.746 | 1 | — |
| − HMM **and** short-term memory | 10 | 23 / 23 | 0 | **1** | 0.754 | 1 | — |

![Ablation](../../results/evaluation/ablation.png)

What the table shows, layer by layer:

- **Ontology.** This ablation withholds the zone and robot classes that come from the ontology,
  both asserted and HermiT-inferred. The rules therefore lose facts such as `NarrowAisle`,
  `IntersectionZone`, `HazardousZone` and `LowBatteryRobot`. In S07 the robot no longer yields to the forklift at the
  intersection, and in S10 it no longer waits outside the occupied narrow aisle. Mean speed rises
  by 15 %. This is the clearest evidence that the inferred classifications matter.
- **Planner.** Without the plan status, S04 does not reroute around the blocked intersection and
  S09 does not abandon the impossible mission.
- **Fuzzy controller.** All labels still pass, because the rule ceilings remain. However, 31 ticks
  change: without fuzzy control the robot runs at the crisp mode speed (for example 0.8 m/s in
  every "slow" tick) instead of a graded speed that falls with distance. Mean speed is 4 % higher,
  and the speed no longer falls smoothly as a hazard approaches (§9).
- **Short-term memory and HMM.** Each one alone is redundant with the other, and only S08 tick 5 is
  affected:
  - With memory removed, r59 (the HMM) still holds the robot at 0.8 m/s. The remembered distance no
    longer reaches the fuzzy controller, so the speed is not lowered to 0.64 m/s.
  - With the HMM removed, r56 alone gives the same decision as the full system.
  - With **both** removed, only the default r21 applies. The robot proceeds at 1.43 m/s towards a
    worker 2.0 m away. The stopping distance at that speed is 1.71 m, inside the 0.5 m margin,
    so it counts as a near miss. It is not yet unsafe. Under a slightly different detection pattern
    it would be.
- **Bayesian network: an honest negative result.** Removing the BN changes no decision in the 10
  labelled scenarios. In every labelled case, a direct rule (camera sighting r3, KG wet-floor
  report r16, sensor status r2) already reaches the same or a more cautious conclusion. There, the
  BN *corroborates* and *explains*: it supplies posteriors, explaining away and conflict detection.
  It does not decide on its own. Its own decision paths are:
  - r17: P(FloorWet) ≥ 0.6 without a report;
  - r7: P(Person) ≥ 0.2 without a sighting;
  - r12: P(LidarFault) ≥ 0.5.

  None of these is triggered by the labelled scenarios. In addition, the node
  `collision_risk_high` is computed but no rule uses it. The probe in §14.4 was designed to test
  the BN where it *should* matter.

### 14.4 Probe: a wet floor that nobody reported

This probe is a variant of S03 in which the wet-floor report is removed. It is not a labelled
scenario. The only evidence of the hazard is wheel slip from odometry.

| Configuration | Ticks on wet floor | Of which advised nominal | Mean speed on wet floor (m/s) | Max P(FloorWet) | Actions, tick by tick |
|---|---|---|---|---|---|
| Full system | 5 | 2 | 1.05 | 0.161 | proceed ×4, slow ×3, proceed |
| − Bayesian network | 5 | 2 | 1.05 | 0.05 | identical |
| − short-term memory (r56, r60) | 5 | 5 | 1.43 | 0.161 | proceed ×8 |

- **The BN does not catch the hazard.** P(FloorWet) never exceeds 0.161, far below the 0.6 threshold
  of r17. This is correct inference under our assumptions, not a bug. EA-9 says 70 % of wet floors
  are reported, so the *absence* of a report is evidence against a wet floor, and it outweighs
  noisy slip readings.
- **The traction rule r60 catches part of it.** The robot is on the wet floor from tick 3 to
  tick 7. r60 needs *repeated* slip within its short window:
  - tick 3, the first slip, is still at nominal speed;
  - on ticks 4–6, r60 slows the robot to 0.8 m/s;
  - at tick 7, the recent-slip count drops below the threshold and the robot returns to nominal
    speed while still on the wet floor.

  So 2 of the 5 wet ticks are at nominal speed.
- **Without r60** the robot crosses the whole wet patch at 1.43 m/s.

This blind spot only became visible through a probe outside the labelled set. r60 narrows it but
does not close it. A real deployment would need a reported-hazard workflow and floor sensing, not
inference from slip alone.

### 14.5 Explanation completeness

This is an automated check of all 76 decisions against a 10-point rubric. It measures completeness
and faithfulness. It is **not** a user study of whether people find the explanations useful.

| Criterion | Satisfied |
|---|---|
| E1 names the deciding rule and its wording | 76 / 76 |
| E2 faithful: cited rules are exactly the rules in the proof | 76 / 76 |
| E3 cites ontology knowledge (axiom; inferred or asserted) | 76 / 76 |
| E4 cites probabilities with their thresholds | 76 / 76 |
| E5 cites the fired fuzzy rules whenever the robot moves | 76 / 76 |
| E6 states the plan status | 76 / 76 |
| E7 reports missing information whenever a reading is missing | 76 / 76 |
| E8 every conflict comes with its resolution | 76 / 76 |
| E9 says why the speed is not nominal whenever it is lower | 76 / 76 |
| E10 carries the advisory notice | 76 / 76 |

E2 is the important criterion. The explanation is built from the Prolog proof tree itself
(`prove/2`), so it cannot cite a rule that did not take part in the decision.

### 14.6 Timing

At seed 42, the full system takes **208.9 ms per tick on average (p95 360.4 ms)** on a Windows 11
laptop. This covers HermiT classification, the Prolog proof, BN and HMM inference, fuzzy control
and the KG update.

The other rows of `ablation.csv` and `robustness.csv` show 400–500 ms. They were measured while
other jobs (the dashboard build and the Prolog tests) ran on the same machine. That is why, for
example, removing the BN appears *slower*. Those timing columns should be read as load-dependent,
not as per-layer costs.

Either way, the system is far too slow and too variable for a safety function (§16).

## 15. The extension: effect and limitations

> **Status (blocker B2).** The assignment selects one of five extensions by the last digit of the
> team leader's roll number. The mapping table was not in the PDF we have. We implemented the
> **hidden Markov model** because integration testing on S08 showed a concrete need for it. The
> extension is switchable (`config/settings.yaml → extension.selected`), and
> [`docs/extension.md`](../extension.md) shows what the core system already contains for the other
> four options.

**Problem.** The Bayesian network judges every tick on its own. In S08 the camera misses the worker
for one tick while the LiDAR is blind to people. A memoryless system then returns to 1.43 m/s with
the worker about 2 m ahead (the near miss in §14.3). Rule r56 patches this heuristically: a sighting
persists for 3 ticks. The HMM is the principled version: belief carried over time with a calibrated
probability.

**Model.**

- **Hidden state:** X_t ∈ {absent, present}, meaning "a person is on the robot's route within 8 m".
- **Observations:** camera ∈ {detect, none, missing} and LiDAR ∈ {return, none, missing}. The two
  sensors are conditionally independent given X_t.
- **Missing readings:** a missing reading has likelihood 1 in both states, so it carries no
  information (the open-world treatment). It is never read as "no person".
- **Parameters:** stated expert assumptions EA-12 and EA-13.
- **Algorithms** (Rabiner, 1989) in [`robomind/extension/hmm.py`](../../robomind/extension/hmm.py):
  forward filtering, forward–backward smoothing, Viterbi decoding, supervised MLE, and Baum–Welch
  EM. The tests check the first three against brute-force enumeration.

**Integration.** Each tick, the filter's P(person on path) reaches Prolog as `prob(person_track, P)`.
Rule **r59** derives `person_possible` when P ≥ 0.2. From there the chain r20 → r22 → r29 reduces
the speed.

**Evaluation** ([`results/hmm/hmm_report.md`](../../results/hmm/hmm_report.md)). The data are
SYNTHETIC: 300 training and 200 test episodes, with seeds 42 and 43. The test set contains 588
person-present ticks, 101 onset ticks, and 46 ticks where a person is on the path but the camera
reports nothing. The table below uses the expert parameters and online methods only.

| Method | Flags onset ticks | Flags present-but-camera-silent ticks | False flags | Brier score |
|---|---|---|---|---|
| Single tick (no memory) | 0.970 | 0.804 | 0.018 | 0.0145 |
| HMM filter | 0.871 | 0.891 | 0.031 | 0.0103 |
| Union of camera rule, single tick and filter (**what the pipeline does**) | 0.970 | 0.891 | 0.038 | 0.0127 |

The union keeps the fast onset of the camera rule and the persistence of the filter. The price is
about twice as many false flags. A false flag costs throughput (the robot slows for nothing), not
safety.

**Learned against expert parameters.** Supervised MLE and Baum–Welch, which uses no labels and
converged in 7 iterations, agree with each other within about 0.02.

| Parameter | Expert | Supervised MLE | Baum–Welch |
|---|---|---|---|
| P(present → present) | 0.900 | 0.802 | 0.788 |
| P(absent → present) | 0.050 | 0.025 | 0.027 |
| P(camera detect \| present) | 0.900 | 0.926 | 0.945 |
| P(LiDAR return \| absent) | 0.100 | 0.007 | 0.006 |

The learned filter is better calibrated (Brier 0.0086 against 0.0103) and raises fewer false
flags (0.012 against 0.031). We still keep the conservative expert values. The low learned
P(LiDAR return | absent) reflects a simulated warehouse with few non-person obstacles, and it would
not transfer to a real site.

**Effect in the integrated system — S08 replay.**

| Tick | True distance (m) | Camera | Single-tick P | HMM filter P | BN P(person) | Decision |
|---|---|---|---|---|---|---|
| 4 | 2.4 | detect | 0.833 | 0.988 | 0.024 | slow 0.8 |
| 5 | 2.0 | **none** | 0.017 | **0.217** | 0.0001 | slow 0.64 |
| 6 | 1.7 | detect | 0.833 | 0.754 | 0.024 | stop |

At tick 5 every memoryless estimate collapses, but the filter stays above 0.2, so r59 holds the
robot at reduced speed. It does this independently of r56. The ablation (§14.3) quantifies the
effect:

- with r56 removed, the HMM alone prevents the near miss;
- with both r56 and the HMM removed, the near miss occurs.

**Limitations.**

- **Onset lag:** the filter alone flags 87 % of onset ticks, against 97 % for the camera rule. That
  is why the pipeline takes the union.
- **More false flags:** the slowly decaying belief roughly doubles them.
- **Coarse state:** there are only two states, one person, and no distance in the state. r56 still
  supplies the estimated distance to fuzzy control.
- **Constant transitions:** they ignore the zone type, although a shared zone should have a higher
  P(absent → present).
- **Synthetic data:** all parameters come from experts or synthetic data.
- **Redundancy:** in the labelled scenarios the HMM is redundant with r56 (§14.3: 0 ticks change
  when it alone is removed). Its value shows only when the heuristic memory is absent, or in
  longer dropouts than the 3-tick window of r56.

## 16. Safety and ethical risks, and safeguards

**Risks:**

- **Wrong probabilities.** The CPTs are expert assumptions, not measurements. §8 shows the learned
  values differ: P(LidarFault) 0.02 against 0.053. If the network is miscalibrated, its posteriors
  are confidently wrong. S08 is such a case.
- **Synthetic evaluation.** The scenarios, labels and sensor models are ours. Passing 10 of 10
  shows the system meets *our* labels on *our* simulator; it says nothing about real-world
  reliability. The labels still need review by a domain expert (blocker B3).
- **Unknown hazards.** The unreported wet floor showed a blind spot that the labelled scenarios did
  not reveal. r60 narrows it but does not close it (§14).
- **Automation bias.** A supervisor may trust a confident explanation too much, or approve
  overrides without thinking. Equally, frequent false alarms (camera false positives) may train
  people to ignore warnings.
- **Privacy.** The system detects and tracks people, and logs observations of workers.
- **Latency.** Ticks take about 200 ms on average (p95 360 ms) in Python with HermiT and a
  Prolog subprocess, and about twice that under load (§14.6). That is
  far too slow and too unpredictable for a safety function.

**Safeguards built in:**

1. **Advisory only.** There is no hardware interface. Every screen and the API carry the advisory
   banner.
2. **Safety dominance.** Speed = min(fuzzy, rule ceiling). Stop, wait and abandon force 0. A layer
   can only make the robot *more* cautious.
3. **Missing data is never read as clear.** This is enforced by guarded NAF, explicit `missing`
   status and `info_needed`.
4. **Hazards to people are never explained away.** If the camera sees a person, the person is
   treated as present, whatever the BN says.
5. **Overrides are vetoed by hard rules** (r48, r49, r57, r58). A supervisor cannot order PROCEED
   through a person or an occupied narrow aisle. Overrides that make the robot safer (WAIT) are
   always accepted.
6. **Transparency.** Every decision names its rules, axioms, probabilities with thresholds, fuzzy
   rules, plan status, missing information and resolved conflicts. The rubric in §14 checks this
   automatically.
7. **Labelled assumptions and data.** EA-1 to EA-13; SYNTHETIC in file names and headers.

**What a real deployment would need:**

- a certified safety controller (safety PLC) and safety-rated laser scanners with protective
  fields, which stop the robot independently of any software layer;
- a hardware emergency stop;
- a formal risk assessment and verification against ISO 3691-4 and ANSI/RIA R15.08, including
  validation of every assumption on real sensor logs;
- data-protection review of person tracking.

RoboMind could at most sit *above* such a system, as an explainable planning and advisory layer.

---

## Appendix A — Architecture and how to reproduce

```powershell
.\.venv\Scripts\python.exe scripts\check_env.py           # environment self-check
.\.venv\Scripts\python.exe scripts\run_scenarios.py       # 10 scenarios → runs/, results/scenarios/
.\.venv\Scripts\python.exe scripts\evaluate.py            # ablation, robustness, rubric → results/evaluation/
.\.venv\Scripts\python.exe -m pytest -q                   # Python tests
swipl -g run_tests -t halt rules/tests.pl                  # Prolog unit tests
.\.venv\Scripts\python.exe -m uvicorn robomind.api.app:app --port 8000   # dashboard at http://127.0.0.1:8000
```

The README lists every script. The fixed seed is in `config/settings.yaml`.

## Appendix B — Closed versus open world

| | OWL (HermiT) | Prolog |
|---|---|---|
| Assumption | **Open world:** what is not stated is unknown. | **Closed world:** what cannot be proved is false (`\+`). |
| Monotonic? | Yes | No: a new fact can withdraw a conclusion. |
| Used for | Definitions and classification that never depend on missing data | Defaults, exceptions and decisions that must be made now |

The danger is that `path_clear :- \+ obstacle_ahead(_).` succeeds when the LiDAR is unplugged.
"No obstacle detected" is not "no obstacle present". RoboMind avoids this in four ways:

- explicit `missing` status (r2);
- guarded negation (r6);
- missing detectors make the robot *slower* (r8, r27, r30);
- `info_needed` reports what is missing (r50).

The ontology keeps the open world where it is safe. For example, a VehicleOnlyZone is a site rule,
not a statement that no person is present, which is why `ontology_vs_observation` resolves in
favour of the observation. Details: [`docs/cwa_vs_owa.md`](../cwa_vs_owa.md).

## Appendix C — Limitations

- All data is synthetic, and the expert labels are drafts written by the developers.
- The BN corroborates direct evidence but rarely decides on its own (§14), and
  `collision_risk_high` is computed but not used by any rule.
- STRIPS battery levels are a coarse 5 % discretisation. Numeric PDDL (ENHSP, Metric-FF) would be
  more faithful. pyperplan needs 90–130 s on the two-item problems, so the pipeline only solves the
  single-item missions online.
- Membership functions and thresholds are engineering assumptions, not tuned on braking data.
- The HMM has two states and expert or synthetic-data parameters (§15).
- The arbiter detects conflicts one tick at a time. A camera–LiDAR conflict is not carried across
  a missed detection, even though the hazard itself is (§14.2, S08 with seed 5).
- A wet floor that nobody reported is only partly caught, through repeated wheel slip (r60, §14.4).
- Ticks take hundreds of milliseconds, so this is not a real-time system.
- The roll-number mapping for the extension is unconfirmed (blocker B2).

## Appendix D — References

The full list, with what each source is used for, is in [`docs/sources.md`](../sources.md).

**Standards** (qualitative principles only; no numbers taken):

- ISO 3691-4:2023.
- ANSI/RIA R15.08-1-2020.
- IEEE Std 1872-2015.

**Textbooks:**

- Russell & Norvig, *AIMA*, 4th ed., 2021.
- Siegwart, Nourbakhsh & Scaramuzza, *Introduction to Autonomous Mobile Robots*, 2nd ed., 2011.
- Koller & Friedman, *Probabilistic Graphical Models*, 2009.
- Brachman & Levesque, *Knowledge Representation and Reasoning*, 2004.
- Baader et al., *An Introduction to Description Logic*, 2017.
- Bratko, *Prolog Programming for AI*, 4th ed., 2012.
- Ghallab, Nau & Traverso, *Automated Planning*, 2004.

**Papers:**

- Zadeh 1965.
- Mamdani & Assilian 1975.
- Prestes et al. 2013.
- Tenorth & Beetz 2013.
- Rabiner, "A tutorial on hidden Markov models", *Proc. IEEE* 77(2), 1989 (HMM extension).

**Software:** pgmpy, scikit-fuzzy, owlready2, HermiT, pyperplan, SWI-Prolog and rdflib, each
cited in `docs/sources.md`.
