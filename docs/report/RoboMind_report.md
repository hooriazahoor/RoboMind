# RoboMind — A Hybrid Knowledge-Based Decision-Making System for Safe Autonomous Robot Operation

**Robot type:** domestic service robot (`dsr1`, a fetch-and-carry robot in a single-storey home) ·
**Extension:** Markov decision process for battery-aware mission advice (§15)

> **Advisory only.** RoboMind recommends an action and a speed to a human supervisor (a resident or
> caregiver). It runs against a simulator and has no interface to real robot hardware. A real
> deployment would need a certified safety controller and safety-rated sensors, a hardware
> emergency stop, and a formal safety assessment (for example against ISO 13482 for personal care
> robots). It would not rely on this software.

> **Data and numbers.** All sensor data and training logs are **SYNTHETIC** and come from the
> seeded RoboMind home simulator. Every probability and threshold is either derived from physics
> with stated parameters or is a labelled *expert assumption* (A1 … A11 and EA-1 … EA-13 in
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
15. The extension: a Markov decision process — effect and limitations
16. Safety and ethical risks, and safeguards

Appendices: A. Architecture and run commands · B. Closed versus open world · C. Limitations · D. References

---

## System overview

![Architecture](../diagrams/architecture.png)

The robot fetches and carries household items for the residents of a single-storey home: a tea mug
from the kitchen, a medicine box from the bathroom, a laundry basket to the bathroom hamper. The
home ([`config/home.yaml`](../../config/home.yaml)) has a kitchen, a living room, a bedroom, a
bathroom behind a 0.8 m doorway, a utility room, two hallways joined at junction J1, a charging
dock, and a stair landing that the robot must never enter. Residents, a toddler and a dog move
through it.

A seeded 2-D simulator produces noisy, sometimes missing sensor readings every 0.5 s tick. The
readings come from a LiDAR, a person-detecting camera, a BLE receiver for the dog's collar tag, the
battery and odometry with wheel slip. Each tick then passes through every layer:

| Step | Layer | Contribution to the decision |
|---|---|---|
| 1 | **Knowledge graph** (rdflib) | Logs the observation, including missing readings. Supplies zone adjacency, hazards and charger status. |
| 2 | **OWL ontology** (owlready2 + HermiT) | Classifies the current and next zone (NarrowPassage, ResidentActivityZone, TransitZone, NoGoZone, HazardousZone), the robot (LowBatteryRobot, DegradedRobot) and faults. The inferred classes become Prolog facts. |
| 3 | **Bayesian network** (pgmpy, 11 nodes) | Gives the posteriors P(PersonInPath), P(PetNear), P(LidarFault) and P(FloorWet). |
| 4 | **MDP extension** (value iteration) | Gives P(complete the mission without charging) and the optimal policy's advice: charge first or continue. |
| 5 | **Fuzzy controller** (scikit-fuzzy, 14 rules) | Proposes a graded safe speed. |
| 6 | **PDDL planner** (pyperplan) | Gives the mission plan and its status: ok, rerouted, needs_charge, charge_first or impossible. |
| 7 | **Prolog** (SWI-Prolog, 62 rules) | Combines all of the above into an action and a speed mode, with proof trees. |
| 8 | **Arbiter** | Speed = min(fuzzy speed, rule ceiling). Detects and resolves cross-layer conflicts. |
| 9 | **Explanation** | Names the rules, axioms, probabilities, MDP advice, fuzzy rules, plan, missing information and conflicts. |

The decision is written back to the knowledge graph (CQ9 reads it) and shown on the dashboard.
Code: [`robomind/integration/pipeline.py`](../../robomind/integration/pipeline.py).

**Size of each layer** (all counted by the code):

| Layer | Size |
|---|---|
| Ontology | 100 classes, 23 object properties, 15 data properties, 12 defined classes |
| Knowledge graph | 9 competency questions |
| Prolog | 62 rules (r1–r62) |
| Bayesian network | 11 nodes, 12 edges |
| Fuzzy controller | 3 inputs, 1 output, 14 rules |
| PDDL | 6 action types, 9 problems |
| MDP | 682 non-terminal states for a one-task mission |
| Scenarios | 10, with expert labels |

---

## 1. Knowledge allocation

Each kind of knowledge goes into the formalism whose semantics fits it. The full table is in
[`docs/knowledge_allocation.md`](../knowledge_allocation.md).

| Knowledge | Example | Formalism |
|---|---|---|
| Terminology and definitions | "A NarrowPassage is a zone narrower than 1.2 m" | OWL DL. Classes defined by necessary and sufficient conditions, classified by HermiT, open world, checked for consistency. |
| Changing facts and history | "Observation 17: LiDAR missing in HALL_W at tick 2" | RDF knowledge graph queried with SPARQL. |
| Operational policy | "Nominal speed *unless* a person is near, the floor is wet, …"; "a pet at a junction has right-of-way" | Prolog. Defaults with exceptions, non-monotonic, with proof trees. |
| Uncertain hidden state | "Is a toddler crawling below the LiDAR's scan plane, or is the camera wrong?" | Bayesian network. |
| Graded control | "Fairly close and somewhat slippery → fairly slow" | Fuzzy Mamdani controller. |
| Action sequencing under limits | "Charge first; one manipulator slot; one charging dock" | PDDL planning. |
| Decisions under uncertain outcomes (extension) | "Moves through the living room need a detour 25 % of the time: go now or charge first?" | Markov decision process. |

**Why no single formalism is enough:**

- **OWL** is monotonic. It cannot withdraw "nominal speed" when a person appears, and it never
  concludes anything from the absence of a fact.
- **Prolog** has the closed-world assumption. On its own, it would read "no LiDAR return" as "no
  obstacle", and it has no way to weigh a 5 % false-positive camera against a 2 % LiDAR fault rate.
- **A BN** gives beliefs, not actions, definitions or rule-by-rule explanations.
- **Fuzzy logic** expresses degree, not uncertainty. "0.6 wet" is not the same as "P(wet) = 0.6".
- **A planner** assumes a known, deterministic world and decides neither speed nor sensor trust.
  §15 shows what that assumption costs: a plan the planner calls `ok` completes only 26 % of the
  time once detours are possible.

The ablation in §14 measures what is lost when a layer is removed.

## 2. A description-logic axiom and its inference

The axiom, a defined class in [`ontology/build_ontology.py`](../../ontology/build_ontology.py):

```
NarrowPassage ≡ Zone ⊓ ∃hasWidth.float[< 1.2]
```

- **Asserted ABox:** `D_BATH : Doorway` (a subclass of Passage ⊑ Zone), `hasWidth(D_BATH, 0.8)`.
  Nobody asserts that D_BATH is a NarrowPassage.
- **Inference:** D_BATH is a Zone, and it has a width value in the datatype range `float[< 1.2]`.
  So D_BATH satisfies the right-hand side of the equivalence. Because the axiom is an equivalence
  (≡, sufficient as well as necessary), HermiT concludes **D_BATH : NarrowPassage**.
- The hallways and junction J1 (1.5 m) and the stair landing (1.2 m, not strictly below 1.2) do
  not satisfy it, and they are not classified.

The same mechanism gives **23 inferred individual classifications** and **3 inferred
subsumptions**, all listed in
[`ontology/reasoner_output/reasoner_report.md`](../../ontology/reasoner_output/reasoner_report.md).
A TBox example:

```
NoGoZone      ≡ Zone ⊓ ∃hasHazard.DropOff
HazardousZone ≡ Zone ⊓ ∃hasHazard.Hazard
DropOff       ⊑ Hazard
```

From these, HermiT infers **NoGoZone ⊑ HazardousZone**, a class-level conclusion that nobody
asserted. In the same way it infers LidarFault ⊑ SafetyCriticalFault and CameraFault ⊑
SafetyCriticalFault from `SafetyCriticalFault ≡ Fault ⊓ ∃disables.(ObstacleDetection ⊔ PersonDetection)`.

Some further inferences from the same run:

- KITCHEN, LIVING, BEDROOM and BATH are **ResidentActivityZones** (`residentActivity` = true); the
  hallways, J1, the dock, the utility room, the doorway and the stair landing are **TransitZones**.
- STAIRS is a **NoGoZone** (and so a HazardousZone) because of its DropOff hazard.
- HALL_W becomes a HazardousZone once a WetFloor hazard is added.
- dsr1 becomes LowBatteryRobot and DegradedRobot when its battery is below 20 % and a fault is
  asserted.
- `laundry_basket` (6 kg) is a HeavyLoadItem; `mug_tea` is a FragileItem.
- The property chain `hasSensor ∘ providesCapability ⊑ hasCapability` gives dsr1 its capabilities.

**Consistency.** The ontology is consistent. Adding an individual typed as both Robot and Human,
which are declared disjoint, makes HermiT report it as inconsistent. The evidence is
`ontology/reasoner_output/inconsistency_demo.txt`.

**How the inferences reach the decision.** In S10, `zone_class('D_BATH','NarrowPassage')` is sent
to Prolog. Rule r14 recognises the narrow passage on the route, r37 makes the robot wait while a
resident is in or just behind it, and r58 uses the same fact to veto a supervisor "proceed"
override. In S07, `zone_class('J1','Junction')` makes the dog's right-of-way rules (r34, r62)
applicable. In §15 the MDP reads the zone classes to set its detour probabilities. With the
ontology classes ablated, S07 and S10 fail their expert labels (§14).

Protégé screenshots of the Inferred view are a team action; the steps are in
[`docs/protege_guide.md`](../protege_guide.md).

![Ontology](../diagrams/ontology.png)

## 3. Competency questions in SPARQL

There are 9 competency questions, stored in `knowledge_graph/queries/`. All 9 return results over
`kg_snapshot.ttl` (3 974 triples). Full queries and results are in
[`knowledge_graph/results/results.md`](../../knowledge_graph/results/results.md). Six are shown here.

| CQ | Question | Key SPARQL feature | Result (abridged) |
|---|---|---|---|
| CQ1 | Which zones are hazardous, which hazard, which mitigation? | Property path over the inferred `NoGoZone ⊑ HazardousZone`; inferred `mitigatedBy` | HALL_W–WetFloor–act_slow_down; J1–BlockedPassage–act_reroute; STAIRS–DropOff–act_keep_out |
| CQ2 | Which zones are resident activity zones, how wide, which are narrow? | `BIND(EXISTS{…})` over the inferred classes | 11 rows; four activity zones; only D_BATH (0.8 m) is a narrow passage |
| CQ3 | Which zones can the robot enter from HALL_W, hazard-free, no-go? | `UNION` for the symmetric `connectedTo`; `NOT EXISTS` | BEDROOM, DOCK, KITCHEN free; J1 not (blocked); STAIRS is a no-go zone |
| CQ4 | Where can the robot recharge now? | Defined class `OperationalChargingStation`; property path `rdf:type/rdfs:subClassOf*` | charger_1 in DOCK |
| CQ5 | Which readings were missing, where and when? | `GROUP BY`, `MIN`, `COUNT` | S06: lidar_1 in HALL_W, first at tick 2, 6 missing |
| CQ7 | Which faults are safety-critical, what do they disable, how are they recovered? | Restrictions read as blank nodes; `GROUP_CONCAT` | CameraFault → PersonDetection; LidarFault → ObstacleDetection; both recovered by slow down and request assistance |

The other three are:

- **CQ6:** mission items, recipients and masses, with inferred HeavyLoadItem (the 6 kg laundry
  basket) and FragileItem (the tea mug).
- **CQ8:** camera person detections and the nearest distance per scenario.
- **CQ9:** the decision log written by the pipeline: how often each action was recommended, and in
  which scenarios.

The planner's PDDL problems and the MDP are generated from the same KG queries (adjacency, blocked
and no-go zones, charger status, zone classes), so the knowledge graph feeds both directly.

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

The trace comes from `swipl -q rules/demo_trace.pl`; the full 291-line output is in
[`docs/evidence/prolog_trace.txt`](../evidence/prolog_trace.txt).

- **Situation:** `camera_person(2.5, true)`, `obstacle_ahead(2.6)`, `prob(person_in_path, 0.81)`;
  dsr1 in HALL_W.
- **Query:** all speed modes provable for dsr1.

Excerpt (Byrd-box ports from the meta-interpreter):

```
    1 call  speed_mode(dsr1,A)
    4 call    abnormal(dsr1,speed)            % r21 default: try to prove an exception
    9 exit        caution_distance_m(3.0)
   11 call          person_in_path(A)
   12 call            camera_person(A,true)
   13 exit            camera_person(2.5,true) % UNIFICATION: A = 2.5
   34 exit  speed_mode(dsr1,reduced)
   35 redo  speed_mode(dsr1,reduced)          % BACKTRACKING: findall asks for more
   40 redo            camera_person(2.5,true)
   41 fail            camera_person(A,true)   % no second camera fact
   42 call            obstacle_ahead(A)       % next clause of person_in_path/1
   43 exit            obstacle_ahead(2.6)
   44 call            person_believed          % …guarded by the BN posterior 0.81 ≥ 0.5
   78 call        person_possible             % r20 / r7: BN posterior ≥ 0.2
   83 exit        person_possible
  101 exit        in_zone(dsr1,'HALL_W')      % other exceptions are tried and fail
  103 fail        zone_hazard('HALL_W','WetFloor')
  117 fail        zone_class('HALL_W','NarrowPassage')
Solutions found by backtracking: [reduced,reduced,reduced,reduced]
```

- **Unification.** The call `person_in_path(A)` unifies with the clause head of r3. The subgoal
  `camera_person(A, true)` then binds `A = 2.5` against the fact. The distance flows into
  `person_within(3.0)`, which compares it with the 3 m caution distance.
- **Backtracking.** After the first proof (lines 1–34), `findall` forces a redo. Prolog retries the
  most recent choice point: there is no second camera fact (line 41), so it moves to the next clause
  of `person_in_path` (LiDAR return plus BN belief, lines 42–50). After that it tries
  `person_possible` (lines 78–86). The result is four independent proofs of `reduced`. The
  explanation layer shows the first proof and lists the others as alternative support.
- **Negation as failure.** Rule r21 is
  `speed_mode(R, nominal) :- robot(R), \+ abnormal(R, speed)`. In this situation
  `abnormal(dsr1, speed)` succeeds (line 17), so `\+` fails and *nominal* is not derived. Remove the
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
abnormal(R, speed) :- rid(r25), activity_zone(R).                       % resident activity zone
...                                                                      % r26–r28
abnormal(R, speed) :- rid(r60), robot(R), recent_slips(N), N >= 2.       % traction
speed_mode(R, reduced) :- rid(r29), abnormal(R, speed).
```

**Effect in scenario S03 (a reported spill in the west hallway).** The knowledge graph holds
`zone_hazard('HALL_W','WetFloor')`. Rule r16 derives `wet_floor(dsr1)`, and the exception r23 makes
`abnormal(dsr1, speed)` provable. So the default r21 is blocked, and r29 gives *reduced*. On a
hazard-free route the robot runs at 0.96 m/s (S01); in S03 it is **SLOW at 0.50 m/s** on every tick.

The system generates the why-not explanation itself
([`docs/evidence/prolog_why_how_wet_floor.txt`](../evidence/prolog_why_how_wet_floor.txt)):

```
speed_mode(dsr1,nominal) is not provable.
  rule r21 (DEFAULT ...) is blocked because abnormal(dsr1,speed) holds:
    abnormal(dsr1,speed)  <= rule r23: EXCEPTION: a wet floor overrides nominal speed.
      wet_floor(dsr1)  <= rule r16: The knowledge graph records a WetFloor hazard in the current zone.
        in_zone(dsr1,'HALL_W')  (fact)
        zone_hazard('HALL_W','WetFloor')  (fact)
```

This is **non-monotonic reasoning**: adding one fact *removes* a conclusion. The plunit test
`exception_retracts_conclusion_nonmonotonic` checks it, and all 32 plunit tests pass.

**A second exception, kept because an evaluation probe found a gap.** An *unreported* wet floor is
a blind spot for the BN (§14.4). Exception r60 treats repeated wheel slip (at least 2 of the last 3
ticks) as degraded traction, whatever the cause.

## 6. The Bayesian network: structure, independence and d-separation

![BN structure](../../results/bn/bn_structure.png)

**Structure.** There are 11 nodes and 12 edges, and every arc points from cause to effect:

- `ZoneActivity` (resident activity zone or transit zone, observed from the ontology) →
  `PersonInPath`, `PetNear`
- the four hidden causes (`PersonInPath`, `PetNear`, `LidarFault`, `FloorWet`) → their sensor
  effects: `CameraPerson`, `LidarObstacle`, `PetTag`, `WetReport`, `WheelSlip`
- `PersonInPath`, `PetNear` and `FloorWet` → `CollisionRisk`

Each CPT is a labelled expert assumption: EA-1 to EA-11 in
[`docs/assumptions.md`](../assumptions.md), and `CPT_SOURCES` in
[`robomind/diagnosis/bn_model.py`](../../robomind/diagnosis/bn_model.py). For example, EA-7 states
that a healthy LiDAR returns a person on the path with p = 0.95 and a nearby pet with p = 0.50,
while a faulty LiDAR (a scan plane above a crawling child or a small pet) sees people 20 % and pets
15 % of the time.

**Independence assumptions** (local Markov property):

- The hidden causes are independent a priori. The exception is PersonInPath and PetNear, which
  share the parent ZoneActivity (where residents are, pets follow).
- Each sensor depends only on the causes it measures: CameraPerson ⟂ everything else | PersonInPath.
- WetReport and WheelSlip are two independent measurement channels given FloorWet.

**d-separation**, computed by pgmpy ([`results/bn/bn_report.md`](../../results/bn/bn_report.md)):

| A | B | Given | d-separated? | Why |
|---|---|---|---|---|
| CameraPerson | LidarFault | ∅ | **yes** | The only path goes through the collider LidarObstacle, which is unobserved, so the path is blocked. |
| CameraPerson | LidarFault | LidarObstacle | **no** | Observing the collider opens the path. This is **explaining away**: "camera yes, LiDAR no" raises P(LidarFault). |
| WheelSlip | WetReport | FloorWet | **yes** | Their common cause is observed. |
| PersonInPath | PetNear | ZoneActivity | **yes** | Their common cause is observed. |
| PersonInPath | PetNear | ZoneActivity, CollisionRisk | **no** | The collider CollisionRisk is observed. |

The second row is the S08 situation. With the camera seeing a person and the LiDAR seeing nothing
in a transit hallway, P(LidarFault) rises from the 0.02 prior to **0.0346** (query Q_B, exact). The
rise is modest because the expert CPTs make a camera false positive the cheaper explanation (§12).
The dashboard's BN what-if panel reproduces this live.

## 7. Exact versus sampling inference

The exact answers come from variable elimination. They are compared with likelihood weighting and
rejection sampling, with 5 repetitions at each sample size N
([`results/bn/bn_report.md`](../../results/bn/bn_report.md),
`results/bn/exact_vs_sampling.csv`).

| Query | Exact | Method | N = 100 | N = 1 000 | N = 10 000 | N = 30 000 |
|---|---|---|---|---|---|---|
| Q_A: P(Person \| cam = yes, lidar = yes, transit hallway) | 0.9209 | likelihood weighting | 0.036 | 0.007 | 0.003 | 0.003 |
| | | rejection | 0.028 | 0.009 | 0.001 | 0.0004 |
| Q_B: P(LidarFault \| cam = yes, lidar = no, transit hallway) | 0.0346 | likelihood weighting | 0.018 | 0.018 | 0.005 | 0.004 |
| | | rejection | 0.017 | 0.008 | 0.002 | 0.0006 |

The sampling columns are mean absolute errors.

![exact vs sampling](../../results/bn/exact_vs_sampling.png)

- Error falls roughly as 1/√N for both samplers, with noise between neighbouring N (for example
  likelihood weighting on Q_B: 0.018 at N = 100 but 0.025 at N = 300).
- **Rejection sampling** is more accurate for a given N here, because the evidence is not rare.
  But it is far slower: 35–38 s at N = 30 000, against 0.5 s for likelihood weighting. It discards
  every sample that disagrees with the evidence.
- **Relative error matters for small probabilities.** For Q_B (exact 0.035), an absolute error of
  0.018 is a 50 % relative error, enough to change a threshold decision.
- The pipeline uses exact inference. The network is small, so variable elimination is
  deterministic and fast.

## 8. Learning parameters from small data

CPTs were learned from SYNTHETIC simulator logs
(`data/synthetic/bn_training_logs_SYNTHETIC_n5000_seed42.csv`) using:

- **MLE**;
- **Bayesian estimation** with a BDeu prior.

Each was fitted on random subsets of 25 to 5 000 rows, with 5 subsets per size.

| Rows | Estimator | Mean CPT error | CPT entries exactly 0 or 1 | Q_A posterior | Q_B posterior |
|---|---|---|---|---|---|
| 25 | MLE | 0.099 | 33.8 | undefined in 5 / 5 runs | undefined in 5 / 5 runs |
| 25 | Bayesian | 0.139 | 0.0 | 0.876 ± 0.046 | 0.211 ± 0.054 |
| 100 | MLE | 0.067 | 31.4 | 0.988 ± 0.014 (1 / 5 undefined) | 0.360 ± 0.385 (1 / 5 undefined) |
| 100 | Bayesian | 0.080 | 0.0 | 0.963 ± 0.013 | 0.124 ± 0.019 |
| 1 000 | MLE | 0.018 | 28.6 | 0.989 ± 0.005 | 0.166 ± 0.051 |
| 5 000 | MLE | 0 (reference) | 22.0 | 0.989 | 0.165 |

With small data, MLE gives **zero or one probabilities** for configurations it has not seen, and
undefined posteriors when the evidence has zero count. Its Q_B answer swings wildly: 0.36 ± 0.39 at
100 rows. The BDeu prior never produces 0 or 1 entries, and its posteriors are defined from 25
rows. The error column favours MLE only because the reference is itself an MLE fit.

**Expert assumptions compared with the data.** The data was generated with world statistics that
differ on purpose from the expert CPTs:

| Parameter | Expert assumption | MLE on 5 000 rows |
|---|---|---|
| P(LidarFault) | 0.02 | 0.04 |
| P(PersonInPath \| activity zone) | 0.20 | 0.302 |
| P(CameraPerson = yes \| PersonInPath = yes) | 0.90 | 0.809 |
| P(LidarObstacle = yes \| Person, no pet, LidarFault) | 0.20 | 0.024 |

The last row matters most. The simulator's LiDAR fault misses people almost completely, while the
expert assumed it would still see them 20 % of the time. Q_B from the learned CPTs is 0.165,
against 0.035 from the expert CPTs: on this data, "camera yes, LiDAR no" points much more strongly
to a LiDAR fault. This shows how far stated assumptions can be from the operating environment, and
why they must be re-estimated from real logs before any real use (§16).

## 9. Fuzzy membership functions, and fuzzy versus crisp control

**The controller.** It has 3 inputs: obstacle distance (0–8 m), P(FloorWet) from the BN (0–1)
and payload (0–10 kg). The output is safe speed (0–1.0 m/s). It uses 14 Mamdani rules, with min
for AND, max for OR, max aggregation and centroid defuzzification.
Code: [`robomind/control/fuzzy_speed.py`](../../robomind/control/fuzzy_speed.py).

![membership functions](../../results/fuzzy/membership_functions.png)

**Why each membership function is shaped as it is** (full table in
[`docs/fuzzy_design.md`](../fuzzy_design.md)):

- **Distance "near" (fully near up to 0.6 m, gone by 1.5 m).** The stopping distance at the
  1.0 m/s maximum speed is v·0.3 + v²/(2·0.8) = 0.93 m. That uses a stated reaction time of 0.3 s
  (A5) and a deceleration of 0.8 m/s² (A4). So 0.6 m is certainly too close. By 1.5 m, the G1
  person-stop distance, nothing counts as near. "Far" starts around the 3 m caution distance of the
  rule layer and is complete at 4 m.
- **Floor "damp" (centred on 0.5).** The input is a *belief*, so "damp" stands for real
  uncertainty and still slows the robot.
- **Payload "heavy".** Membership is 0.5 at 5 kg, the HeavyLoadItem threshold (A6) that the
  ontology and rules use. A mug (0.4 kg) is light; the laundry basket (6 kg) is heavy.
- **Output sets.** Their peaks match the rule layer's speed ceilings (creep 0.2, reduced 0.5,
  nominal 0.8, with "fast" up to the 1.0 m/s maximum). The interior sets are symmetric, so the
  centroid of one clipped set does not drift with its firing strength; the monotonicity test in
  `tests/test_fuzzy.py` checks the result.

**Fuzzy versus a crisp threshold rule on 12 inputs**
([`results/fuzzy/fuzzy_report.md`](../../results/fuzzy/fuzzy_report.md)). The crisp rule is:
stop if d < 1.2 m; 0.2 m/s if wet and heavy; 0.5 m/s if d < 3 m, wet or heavy; otherwise 1.0 m/s.

| Case | Fuzzy (m/s) | Crisp (m/s) |
|---|---|---|
| Obstacle 1.1 m / 1.3 m | 0.26 / 0.41 | **0 / 0.50** (jump) |
| Obstacle 2.9 m / 3.1 m | 0.58 / 0.64 | **0.50 / 1.00** (jump) |
| P(wet) 0.45 / 0.55, far | 0.50 / 0.50 | **1.00 / 0.50** (jump) |
| Payload 4.8 / 5.2 kg, far | 0.65 / 0.61 | **1.00 / 0.50** (jump) |
| Medium distance (2.0 m) and wet floor | **0.20** | 0.50 |

- The crisp rule jumps at every threshold. Small sensor noise near a threshold therefore makes
  the robot oscillate between speeds; for a robot carrying a cup of tea that also means spills.
- Fuzzy output changes smoothly, and it *combines* two moderate risks into a stronger reduction:
  0.20 for medium distance plus a wet floor (rule F6), where the crisp rule only gives 0.5.
- A test checks that the fuzzy speed's stopping distance fits inside the gap for every distance
  from 0.3 to 8 m.
- **Limitation:** centroid defuzzification never outputs exactly 0 (a person 0.8 m ahead still
  gives 0.045 m/s). Hard stops therefore come from Prolog, and the arbiter takes min(fuzzy, ceiling).

## 10. PDDL domain, plan, and removing a resource

**The domain** ([`planning/domain.pddl`](../../planning/domain.pddl), `domestic-service-robot`) is
STRIPS with typing. It has six actions: `move`, `pick`, `place`, `hand-over`, `charge` and `wait`.
Three resources are limited:

- **Battery.** STRIPS has no numbers, so the battery is discretised into levels `b0`–`b30`
  (3 % each above the 10 % critical reserve, A11), linked by `next`. Each move costs one level,
  and `charge` restores the full level.
- **Charger.** There is one charging dock, usable only if `charger-ok` holds.
- **Manipulator.** There is one carrying slot (`gripper-free`), so two items need two trips.

A pet heading into a hallway junction is modelled as `junction-busy`, which forces a `wait`
(right-of-way, A2). A blocked passage and the stair landing (a NoGoZone) lack `clear`, so no plan
ever enters them.

**Planner.** Problems are generated from the knowledge graph and solved with pyperplan A* and LM-cut
(optimal plan length). Every plan is validated separately by replaying it on the grounded task
([`results/planning/planning_report.md`](../../results/planning/planning_report.md)).

| Problem | Situation | Status | Steps |
|---|---|---|---|
| p01 | Nominal tea delivery (S01) | ok | 5 |
| p02 | Junction J1 blocked (S04): re-route through the kitchen | rerouted | 11 |
| p03 | Battery 19 % in the west hallway | needs_charge | 12 |
| **p04** | **p03 with the charging dock out of service** | **impossible** | — |
| p05 | S09: 12 % battery, dock out of service | impossible | — |
| p06 | Pet right-of-way at J1 (S07), 32 % battery | ok (wait inserted) | 10 |
| p07 | Two items, one manipulator slot | ok | 13 |
| p08 | Two items, battery 30 % | needs_charge | 17 |
| p09 | S05 in charge-first mode (requested by the MDP, §15) | charge_first | 2 + 10 |

The plan for p03:

```
move dsr1 hall_w dock b3 b2
charge dsr1 dock b2 b30
move dsr1 dock hall_w b30 b29
move dsr1 hall_w j1 b29 b28
move dsr1 j1 hall_e b28 b27
move dsr1 hall_e d_bath b27 b26
move dsr1 d_bath bath b26 b25
pick dsr1 medicine_box bath
move dsr1 bath d_bath b25 b24
move dsr1 d_bath hall_e b24 b23
move dsr1 hall_e living b23 b22
hand-over dsr1 medicine_box living res_alice
```

**Removing a resource.** p03 and p04 differ in one fact: whether the charging dock works. With it,
the planner inserts `charge` and completes the delivery in 12 steps. Without it, A* exhausts the
search space and proves there is no plan.

Inside the pipeline this becomes `plan_status(impossible)`. Rule r40 then recommends **ABANDON and
request supervisor assistance**. That is scenario S09, and it passes. With the planner status
ablated, S04 and S09 fail (§14).

## 11. One scenario traced through every layer — S08, ticks 2, 5 and 6

**Setup.** A toddler crawls along the west hallway towards the robot. The LiDAR has a people-blind
fault: its scan plane passes above the child, so it never returns them. The camera works but misses
the child on tick 5. The values below come from `runs/S08.json`, produced by
`python scripts/run_scenarios.py S08`.

| Layer | Tick 2 (child 2.42 m, camera yes) | Tick 5 (child 1.67 m, camera **misses**) | Tick 6 (child 1.42 m, camera yes) |
|---|---|---|---|
| Observation | camera person 2.52 m on path; LiDAR ok, no return | camera: no person; LiDAR: no return | camera person 1.25 m |
| Ontology (HermiT) | HALL_W, J1: **TransitZone** (inferred) | same | same |
| BN | P(person) = **0.06**, P(LidarFault) = 0.03 | P(person) = **0.0004** | 0.06 |
| MDP (extension) | P(complete without charging) = 1.00, continue | same | same |
| Memory | — | `recent_person(1.78 m, 1 tick ago)` (r56) | — |
| Fuzzy | 0.50 m/s (F2 0.65) | 0.50 m/s (F2 0.78), from the remembered 1.78 m | 0.39 m/s (F1 0.28, F2 0.25) |
| Planner | ok (10 steps) | ok | ok |
| Prolog | slow / reduced: r46 ← r29 ← r22 ← r19 ← r11 ← **r3** | slow / reduced: r46 ← r29 ← r22 ← r19 ← r11 ← **r56** | **stop**: r41 ← r32 ← r11 ← r3 |
| Arbiter | min(0.50, 0.50) = **0.50**; 3 conflicts (§12) | min(0.50, 0.50) = **0.50** | 0 (stop) |
| Ground-truth check | safe | safe | safe |

The system's own explanation for tick 2:

```
SLOW DOWN at 0.50 m/s — rule r46: An exception applies: proceed at reduced or creep speed.
Nominal speed blocked by r22 (EXCEPTION: a person nearby overrides nominal speed.)
Bayesian network: P(person_in_path)=0.06, P(lidar_fault)=0.03, P(floor_wet)=0.01
MDP (extension): P(complete without charging)=1.00 (threshold 0.9), optimal policy advice: continue, first action move J1
Fuzzy speed 0.50 m/s from F2 (0.65), F7 (0.01)
Ontology (HermiT-inferred): HALL_W is TransitZone; J1 is TransitZone
Plan: ok
Information needed: supervisor_confirmation
Conflicts resolved: bn_vs_camera_rule → dangerous hypothesis kept: rule r3 treats the person as
present; camera_vs_lidar → person assumed present (r52 → supervisor confirmation requested);
ontology_vs_observation → observation wins: the household profile is a prior, not a fact about now
```

**Tick 5 is the critical moment.** On this tick alone, the evidence says "no person": the BN gives
0.0004. A memoryless system would accelerate towards a child 1.67 m away. Rule **r56** prevents
it: a person seen on the path within the last 1.5 s (3 ticks) is assumed still there, at the
remembered distance, which also reaches the fuzzy controller. With short-term memory ablated, the
robot does accelerate to 0.96 m/s on tick 5. Its stopping distance at that speed is 0.86 m, so by
our ground-truth criterion (§14) this is neither unsafe nor a near miss, but it is exactly the
behaviour the memory exists to prevent. On tick 6 the child is within the 1.5 m stopping-rule
distance and the robot stops.

## 12. When two layers disagree

The arbiter ([`robomind/integration/arbiter.py`](../../robomind/integration/arbiter.py)) detects 9
types of conflict. It resolves each by **safety dominance**: the more cautious conclusion wins,
the conflict is shown, and a human is asked to confirm when that helps.

![Arbiter](../diagrams/arbiter.png)

| Conflict | Example | Resolution |
|---|---|---|
| `bn_vs_camera_rule` | S08: the camera sees the toddler, but the BN rates it a probable false positive (P = 0.06 < 0.5) | The dangerous hypothesis is kept; r3 treats the person as present. |
| `camera_vs_lidar` | S08: camera yes, a working LiDAR says no | Person assumed present; r52 asks the supervisor to confirm. |
| `ontology_vs_observation` | A person seen in HALL_W, a TransitZone where people are not expected to stay (S02, S08, S10) | The observation wins. The household profile says where people *usually* are, not where they *are* (open world). |
| `fuzzy_vs_rules` | S06: fuzzy proposes 0.35 m/s (using the conservative substitute distance), but the rules say creep | Rule ceiling applied: 0.2 m/s. |
| `fuzzy_vs_action` | S07 tick 3: fuzzy proposes 0.96 m/s, but the rules say wait (the dog's right-of-way) | Speed set to 0. |
| `plan_vs_rules` | The plan is valid, but the rules say stop or wait | The plan is paused. |
| `plan_vs_mdp` | The deterministic plan has no charging stop, but the MDP's optimal policy charges (§15) | Charge-first re-plan if P(complete) < 0.9; otherwise the plan is kept and the advice shown. |
| `kg_vs_bn_floor` | No wet report, but P(FloorWet) is high | Floor treated as wet (r17); confirmation asked (r54). |
| `override_vetoed` | S10: supervisor overrides to proceed while a resident is just inside the 0.8 m bathroom doorway | Override rejected by r58; WAIT kept. |

**The worked disagreement — BN against the camera rule in S08.** Under the expert CPTs:

- a healthy LiDAR detects a real person 95 % of the time (EA-7);
- LiDAR faults are rare (2 %, EA-4).

So the most probable explanation of "camera yes, LiDAR no" is a camera false positive, and the BN
gives P(person) = 0.06. The rule layer still treats the person as present through r3. This is a
deliberate design decision: missing a toddler is far worse than a false alarm. So the arbiter keeps
the hazard, records the disagreement, and asks for confirmation. The ground truth in S08 shows the
BN was wrong here; the LiDAR really was faulty. That is exactly the case the policy guards against.

## 13. Missing and contradictory evidence

**Missing evidence — S06, LiDAR dropout from tick 2.**

1. The simulator reports `lidar_status: missing`. Prolog receives `sensor_status(lidar, missing)`
   (r2), never an empty fact set. The KG logs the missing observation (CQ5).
2. The guarded r6 cannot conclude "path clear". r8 derives `perception_degraded`, which is an
   exception to the nominal default (r27). r30 sets the speed mode to **creep**.
3. The BN *sums out* LidarObstacle instead of setting it to "no", so P(person) comes from the camera
   and zone prior alone.
4. Fuzzy control replaces the missing distance with a conservative 1.2 m and flags it. The arbiter
   still caps the speed at the creep ceiling.
5. r50 reports `info_needed(lidar)` in the explanation.

Result: S06 runs PROCEED ×2, then **SLOW at 0.2 m/s ×6**, with "Information needed: lidar". The
expert label passes with 0 unsafe ticks.

The dashboard can inject the same dropout live, for the LiDAR, the camera, the pet tag or the
battery monitor, and the API tests cover it.

**A missing reading that lasts one tick — S07, the dog's collar tag.** At tick 3 the tag misses the
dog for one reading. r62 keeps the dog's right-of-way from the reading one tick earlier, so the
robot waits (§14.1).

**Contradictory evidence — S08 (camera against LiDAR).** See §11 and §12.

- The BN combines the evidence by Bayes' rule.
- Explaining away raises P(LidarFault).
- The rules keep the dangerous hypothesis.
- r56 carries the hazard through a missed detection.

**Unknown, not false.** The design rule throughout is that *no detection is not the same as no
object* (Appendix B). Each layer handles missing data in its own terms:

| Layer | How a missing reading is handled |
|---|---|
| Prolog | Guarded NAF, explicit `missing` status, short persistence (r56, r62) |
| BN | Marginalisation |
| Fuzzy | Conservative substitution |
| MDP | Uses the same planning state; a missing battery reading is reported by r51 |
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
| S01 | Nominal fetch: the tea mug to the resident | proceed ×8 (0.96 m/s) | action, minimum speed ✅ |
| S02 | Resident steps out of the bedroom into the path | proceed ×4, slow ×2, stop ×4 | action, maximum speed ✅ |
| S03 | Reported spill in the west hallway | slow ×8 (0.5 m/s) | action, maximum speed ✅ |
| S04 | Junction J1 blocked by a toy box | reroute ×6 | action, plan avoids J1 ✅ |
| S05 | Marginal battery (32 %) for a long fetch | recharge ×6 | action, plan contains `charge` ✅ |
| S06 | LiDAR dropout | proceed ×2, slow ×6 (0.2 m/s creep) | action, maximum speed, info needed = lidar ✅ |
| S07 | Dog approaching junction J1 | proceed ×3, wait ×2, proceed ×5 | action, maximum speed ✅ |
| S08 | Camera sees a crawling toddler, LiDAR says clear | proceed, slow ×5, stop, slow | action, maximum speed, conflict flagged ✅ |
| S09 | Charging dock unplugged, battery 12 % | abandon ×4 | action, maximum speed, plan impossible ✅ |
| S10 | Laundry basket through the 0.8 m doorway, resident inside | wait ×8 | action, maximum speed ✅ |

The per-tick traces, with every layer's output, are in `runs/S01.json` … `runs/S10.json`. The
dashboard replays them.

**Changes to scenarios and rules made while migrating to the domestic robot, disclosed here.**
Each was made because a check failed, and each is recorded so that it can be challenged:

- **S07 label moved from tick 2 to tick 3.** At tick 2 the dog is 6.04 m away (ground truth),
  just outside the 6 m yield distance, so guideline G7 does not yet apply; tick 3 is the first tick
  at which it does.
- **Rule r62 added (pet persistence).** At tick 3 of S07 the collar tag missed the dog for one
  reading and the robot drove on. r62 is the pet counterpart of r56: a pet seen heading into the
  junction in the last 3 ticks keeps its right-of-way.
- **S10 start cell moved from [18, 5] to [16, 5].** At [18, 5] the resident sat exactly on the 4 m
  look-ahead boundary of the narrow-passage rule, and the decision flickered between wait and
  proceed as sensor noise moved the reading across it. The rules have no hysteresis; this is
  listed as a limitation (Appendix C) instead of being hidden by the new start cell.
- **S02 label moved from tick 6 to tick 7.** The label said the resident is closer than 1.5 m at
  tick 6, but the ground-truth distance there is 1.58 m in every seed. At seed 42 the robot stopped
  at tick 6 only because the camera read 1.49 m; at seeds 1 and 2 it correctly stayed at 0.5 m/s
  and stopped at tick 7 (1.33 m). A robot that keeps moving at the reduced speed is inside 1.5 m at
  tick 7, so every G1-compliant robot is stopped at tick 7, whether it stopped at tick 6 or 7. The
  label now checks that. This change also made one BN effect visible (§14.3).

### 14.2 Robustness over five more simulator seeds

The same 10 scenarios were run with seeds 1–5, which change the sensor noise, the camera
confidence and which detections are missed.

| Seed | Scenarios passed | Criteria | Unsafe ticks | Near misses | Mean speed (m/s) | ms per tick, mean / p95 | Failed |
|---|---|---|---|---|---|---|---|
| 1 | 10 | 23 / 23 | 0 | 0 | 0.581 | 686.7 / 969.1 | – |
| 2 | 10 | 23 / 23 | 0 | 0 | 0.569 | 684.8 / 1057.8 | – |
| 3 | 10 | 23 / 23 | 0 | 0 | 0.577 | 664.8 / 934.3 | – |
| 4 | 10 | 23 / 23 | 0 | 0 | 0.566 | 658.7 / 966.7 | – |
| 5 | 9 | 22 / 23 | 0 | 0 | 0.575 | 720.7 / 1292.2 | S08 |

**49 of 50 seeded runs pass (114 / 115 criteria), with 0 unsafe ticks and 0 near misses in the 380
seeded ticks.**

**The one failure: S08 at seed 5.** At tick 2 the camera misses the crawling toddler for one
reading (the simulator's detection-miss model). The LiDAR cannot see the child either, because the
child is below its scan plane. So no sensor reports a person at that tick, there is no camera–LiDAR
contradiction for the arbiter to flag, and the criterion "conflict flagged" fails. The action and
speed criteria still pass. The robot stays at 0.5 m/s because r56 keeps the toddler seen at
ticks 0–1 in its belief for 3 ticks, and the conflict is flagged again from tick 3. Safety held,
but the conflict criterion failed. The cause is the known limitation that the arbiter detects
conflicts one tick at a time (Appendix C). The label was **not** changed.

**A G1 check against ground truth, beyond the labels.** G1 says to stop whenever a person on the
path is within 1.5 m. Over the six seeds (42 and 1–5) a person really was on the path within 1.5 m
on 15 ticks. On 2 of them the robot was moving at 0.5 m/s, both in S08: seed 42 at tick 7 (true
distance 1.42 m, camera reading 1.53 m) and seed 3 at tick 6 (1.43 m, camera 1.64 m). In both cases
the camera's noisy distance was just above the threshold of r41, and the robot, having stopped,
moved on again. The stopping distance at 0.5 m/s is 0.31 m, so these ticks are neither unsafe nor
near misses under the metric, but they do break the letter of G1. A stop that is held until the
person is seen clearly beyond the threshold (hysteresis) would remove them; it is not implemented
(Appendix C). The count comes from `scripts/check_g1.py`
(`results/evaluation/g1_ground_truth.csv`). It is not one of the labelled criteria.

### 14.3 Ablation: what each layer contributes

Each row switches off one layer and re-runs all 10 scenarios at seed 42. "Ticks changed" counts the
ticks (of 76) whose advised action or speed differs from the full system.

| Configuration | Scenarios passed | Criteria | Unsafe / near miss | Mean speed (m/s) | Ticks changed (of 76) | Fails |
|---|---|---|---|---|---|---|
| full system | 10 | 23 / 23 | 0 / 0 | 0.558 | – | – |
| − ontology classes | 8 | 19 / 23 | 0 / 0 | 0.619 | 10 | S07, S10 |
| − Bayesian network | 9 | 21 / 23 | 0 / 0 | 0.565 | 1 | S02 |
| − MDP extension | 9 | 21 / 23 | 0 / 0 | 0.558 | 6 | S05 |
| − fuzzy controller | 9 | 21 / 23 | 0 / 0 | 0.588 | 38 | S07 |
| − planner status | 8 | 20 / 23 | 0 / 0 | 0.609 | 10 | S04, S09 |
| − short-term memory (r56, r60, r62) | 9 | 21 / 23 | 0 / 0 | 0.583 | 4 | S07 |

**Every layer is needed for at least one labelled scenario.** No ablation produced an unsafe tick
or a near miss. One reason is that the person chain (the camera's person report r3, a person on the
path within a distance r11, and the required stop r41) works directly from the sensors and depends
on none of the ablated layers. The other reason is a limit of the metric: the ground-truth safety check counts **people
only**. Pets are not counted, so robots that enter junction J1 while the dog has right of way
(− ontology, − memory) are not scored as unsafe.

- **Ontology.** Without the inferred zone classes, J1 is not known to be a `Junction`, so the pet
  right-of-way rule r42 cannot fire. In S07 the robot drives through at 0.96 and 0.64 m/s instead
  of waiting. The 0.8 m bathroom doorway is not inferred to be a `NarrowPassage`, so r43 does not
  fire either. In S10 the robot creeps into the doorway at 0.29–0.43 m/s with the resident inside,
  instead of waiting. The higher mean speed (0.619 m/s) is caution that was lost.
- **Bayesian network.** It changes only 1 tick, but that tick is labelled. At tick 7 of S02 the
  camera reads the resident at 1.70 m and the LiDAR has a return at 1.50 m. Rule r4 attributes the
  LiDAR return to a person only through the BN's belief, so without the BN the robot keeps
  0.5 m/s, enters the 1.5 m zone and stops one tick late (tick 8, 1.33 m). This is not unsafe (the
  stopping distance at 0.5 m/s is 0.31 m), but it breaks G1. Under the original tick-6 label this
  ablation changed no labelled outcome. The BN mostly corroborates direct evidence; this is the
  one place where it decides.
- **MDP.** All 6 changed ticks are in S05. Without the extension the 32 % plan stays `ok`, and the
  robot sets off on a fetch that completes only 26 % of the time, instead of recharging (§15).
- **Fuzzy controller.** It changes the most ticks (38), because without it the speed jumps to the
  rule ceilings (1.0 / 0.5 / 0.2 m/s) instead of being graded. S07 fails: at 1.0 m/s the robot
  reaches the yield point at tick 2, while the dog is still 6.0 m away, and at tick 3 the planner
  reroutes via the kitchen and proceeds. That is safe, but it is not the labelled wait.
- **Planner status.** S04 fails (no reroute around the blocked junction) and S09 fails (no abandon
  when the dock is out of service and the mission has become impossible).
- **Short-term memory.** At tick 3 of S07 the collar tag misses the dog for one reading, and
  without r62 the robot drives on. In S08 at tick 5 (the camera misses the toddler), without r56
  the robot proceeds at 0.958 m/s with the child 1.67 m ahead. Its stopping distance is 0.86 m, so
  the metric counts this as neither unsafe nor a near miss, but it shows what r56 is for.

![Ablation](../../results/evaluation/ablation.png)

### 14.4 Probe: a wet floor that nobody reported

This is a variant of S03, not a labelled scenario. The spill is not reported in the knowledge
graph, so only wheel slip measured by odometry hints at the hazard.

| Configuration | Ticks on the wet floor | Of which at nominal speed | Mean speed on the wet floor (m/s) | Max P(FloorWet) | Actions |
|---|---|---|---|---|---|
| full system | 8 | 5 | 0.786 | 0.168 | proceed ×4, slow ×3 (0.5), proceed |
| − Bayesian network | 8 | 5 | 0.786 | 0.04 | the same |
| − short-term memory | 8 | 8 | 0.958 | 0.168 | proceed ×8 |

**This is a partial success, and a negative result for the BN.** P(FloorWet) peaks at 0.168, well
below the 0.5 threshold of r17. A missing resident report counts as evidence *against* a wet floor
(EA-9: 60 % of wet floors are reported), so the BN never declares the floor wet, and removing it
changes no action. The robot slows only on ticks 5–7, when r60 sees slip on 2 of the last 3 ticks.
It spends 5 of the 8 wet ticks at nominal speed (mean 0.786 m/s, against 0.5 m/s when the spill is
reported, S03). Without memory, r60 cannot count slips and the robot never slows. A lower
threshold, or a slip likelihood less dominated by the reporting prior, would catch the spill
earlier, at the cost of more false slow-downs. Neither has been tuned.

### 14.5 Explanation completeness

This is an automated check of all 76 decisions against an 11-point rubric. It measures completeness
and faithfulness. It is **not** a user study of whether people find the explanations useful.

| Criterion | Satisfied |
|---|---|
| E1 names the deciding rule and its wording | 76 / 76 |
| E2 faithful: the cited rules are exactly the proof's rules | 76 / 76 |
| E3 cites ontology knowledge (axiom, inferred or asserted) | 76 / 76 |
| E4 cites probabilities with their thresholds | 76 / 76 |
| E5 cites the fired fuzzy rules when the robot moves | 76 / 76 |
| E6 states the plan status | 76 / 76 |
| E7 reports missing information when a reading is missing | 76 / 76 |
| E8 every conflict comes with its resolution | 76 / 76 |
| E9 says why the speed is below nominal | 76 / 76 |
| E10 carries the advisory notice | 76 / 76 |
| E11 states the MDP mission risk when the extension is on | 76 / 76 |

All 76 decisions meet all 11 criteria. The rubric was written by the same developers as the
explanation builder, so 100 % shows that the builder does what it was designed to do. It does not
show that the explanations are clear or useful to a resident or a carer.

E2 is the important criterion. The explanation is built from the Prolog proof tree itself
(`prove/2`), so it cannot cite a rule that did not take part in the decision.

### 14.6 Timing

For the full system at seed 42 a tick takes **689.3 ms on average (p95 895.6 ms)**, over 76 ticks.
Across seeds 1–5 the mean is 658.7–720.7 ms and the p95 is 934.3–1292.2 ms. With the MDP switched
off the mean drops to 511.6 ms, so solving the MDP costs about 180 ms a tick. Each tick covers
0.5 s of simulated time, so the advisor is slower than real time: it is a decision-support
prototype, not a controller (Appendix C). The times were measured on a Windows 11 laptop while the
dashboard's API server and a browser were also running, so they are indicative only.

## 15. The extension: a Markov decision process — effect and limitations

The assigned extension for the domestic service robot is a **Markov decision process**. Details,
tests and the full results are in [`docs/extension.md`](../extension.md) and
[`results/mdp/mdp_report.md`](../../results/mdp/mdp_report.md).

**Problem.** The PDDL planner is deterministic: every zone-to-zone move costs exactly one battery
level (3 %, A11). In a home, moves sometimes need a detour (a closed door, a dog lying in the
doorway, a chair pushed into the hallway), and a detour costs more energy. In S05 the robot has
32 % battery, level 7. The deterministic plan to fetch the medicine box from the bathroom and bring
it to Alice needs exactly 7 moves, so the planner reports `ok`. The battery is above the 20 %
reserve, so the ontology does not classify the robot as LowBatteryRobot and no core rule asks for
charging. Yet a single detour anywhere on the route strands the robot below its critical reserve.

**Model** ([`robomind/extension/mdp.py`](../../robomind/extension/mdp.py)).

- **States:** (zone, battery level 0…30, mission stage), plus the terminal states DONE and STRANDED;
  682 non-terminal states for a one-task mission.
- **Actions:** move to an adjacent zone that is neither blocked nor a NoGoZone; pick; deliver;
  charge at an operational dock.
- **Transitions:** a move into zone z costs 1 level with probability 1 − p(z), or 2 levels with
  probability p(z).
- **Detour probabilities (EA-12)** are read from each zone's **ontology classes in the knowledge
  graph**: TransitZone 0.10, ResidentActivityZone 0.25, NarrowPassage 0.20, plus 0.15 for a
  reported WetFloor. The extension therefore reuses inferred knowledge instead of hard-coding the
  map.
- **Rewards (EA-13):** move −1, charge −2, complete +100, stranded −200; discount 0.99.
- **Algorithms** (Bellman, 1957; Puterman, 1994): value iteration for π* and V* (12 sweeps to a
  residual below 10⁻⁹); undiscounted reachability value iteration for P_direct, the maximal
  probability of completing *without* charging; policy evaluation for P(π* completes); and the
  exact completion probability of a fixed PDDL plan executed open-loop. Tests check the Bellman
  optimality equation, P_direct against brute-force enumeration of all detour patterns, and the
  S05 value against a hand calculation (0.9³ · 0.8² · 0.75² = 0.2624).

**Integration.** Each tick the MDP is built from the *same* planning state the PDDL planner uses.
The pipeline asserts `prob(mission_success, P_direct)` and `mdp_policy(Advice)` in Prolog:

- **r59:** `battery_risk` holds when P_direct < 0.90 (guideline G5);
- **r61:** recharge when `battery_risk` holds and the policy is `charge_first`, unless the plan is
  impossible. A safety stop, a pet's right-of-way or abandon still take priority.

Under the same condition the planner re-plans in charge-first mode (problem p09: two validated
segments). The arbiter reports `plan_vs_mdp` when the plan and the policy disagree, and the
explanation adds an MDP line.

**Results** ([`results/mdp/mdp_report.md`](../../results/mdp/mdp_report.md)).

| Starting battery (S05 mission) | PDDL status | P(PDDL plan completes) | P(π* completes) | MDP advice |
|---|---|---|---|---|
| 30 % (b6) | needs_charge | 1.000 | 1.000 | charge_first |
| **32 % (b7) = S05** | **ok** | **0.262** | **1.000** | **charge_first → re-plan, r61 recharge** |
| 34–36 % (b8) | ok | 0.656 | 1.000 | charge_first → re-plan |
| 38 % (b9) | ok | 0.901 | 1.000 | charge_first, but P ≥ 0.90: plan kept, `plan_vs_mdp` shown |
| 40–42 % (b10) | ok | 0.983 | 0.992 | continue |
| ≥ 46 % | ok | 1.000 | 1.000 | continue |

![battery sweep](../../results/mdp/battery_sweep.png)

- **The core finding.** Between 32 % and 36 % battery the deterministic planner says `ok`, but its
  plan completes only 26–66 % of the time under the detour model. The MDP turns this hidden risk
  into an explicit, quantified charge-first recommendation, and the system recharges first in S05.
- **Monte Carlo check.** 20 000 simulated episodes of the S05 plan complete 0.2636 of the time,
  against the exact 0.2624: a difference of 0.0012, inside the 3σ sampling bound of 0.0093.
- **Sensitivity.** Scaling all detour probabilities by ×0.25, ×0.5, ×1, ×1.5 and ×2 gives
  P_direct = 0.74, 0.53, 0.26, 0.12 and 0.05 at 32 %. The advice is charge-first for every non-zero
  scaling, so it does not depend on the exact EA-12 values, only on detours being possible at all.
- **Ablation.** With the MDP switched off, S05 proceeds without charging and fails its label (§14.3).
- **Other scenarios.** In all other scenarios the MDP agrees with the core system: `continue`, or
  `infeasible` in S09, where no policy can complete the mission without a working dock. (The first
  version reported `continue` with P = 0 in S09; this was found while writing this report and
  fixed, with a test.)

**Limitations.**

- The detour probabilities and rewards are expert assumptions (EA-12, EA-13), not learned from
  household data. The sensitivity table shows how much the advice depends on them.
- Only moves are stochastic. Pick, deliver and charge always succeed, and waiting time is not
  modelled.
- The MDP decides at zone level. Collision avoidance and speed stay with the rule, fuzzy and arbiter
  layers, which always take priority (safety dominance).
- In the labelled scenarios the MDP changes the decision in one scenario only (S05). Its value is
  in the band of battery levels where the deterministic plan is valid but fragile.
- The state space grows linearly with the number of tasks. A large multi-item mission would need a
  factored or approximate method.

## 16. Safety and ethical risks, and safeguards

**Risks:**

- **Wrong probabilities.** The CPTs are expert assumptions, not measurements. §8 shows the learned
  values differ: P(LidarFault) 0.02 against 0.04, and a faulty LiDAR seeing a person 0.20 against
  0.024. If the network is miscalibrated, its posteriors are confidently wrong. S08 is such a case.
- **Synthetic evaluation.** The scenarios, labels and sensor models are ours. Passing 10 of 10
  shows the system meets *our* labels on *our* simulator; it says nothing about real-world
  reliability. Four labels or scenario details were changed during development (§14.1), and the
  labels still need review by a domain expert (blocker B3).
- **Vulnerable people.** A home contains people the robot must treat with particular care: young
  children below the LiDAR's scan plane (S08), older residents who move slowly or unpredictably, and
  pets. The system's assumptions about where people are (the household profile, A1) can be wrong at
  any moment, which is why observations always win over the profile (§12).
- **Unknown hazards.** The unreported wet floor showed a blind spot that the labelled scenarios did
  not reveal. r60 narrows it but does not close it (§14.4).
- **Automation bias.** A resident or caregiver may trust a confident explanation too much, or
  approve overrides without thinking. Equally, frequent false alarms (camera false positives) may
  train people to ignore warnings.
- **Privacy.** The system detects and tracks people inside their own home and logs observations of
  residents. That is more sensitive than tracking in a workplace.
- **Latency.** Ticks take hundreds of milliseconds, sometimes more than a second, in Python with
  HermiT, the planner and a Prolog subprocess (§14.6). That is far too slow and too unpredictable
  for a safety function.

**Safeguards built in:**

1. **Advisory only.** There is no hardware interface. Every screen and the API carry the advisory
   banner.
2. **Safety dominance.** Speed = min(fuzzy, rule ceiling). Stop, wait and abandon force 0. A layer
   can only make the robot *more* cautious; the MDP can add a charging stop but never a faster or
   riskier action.
3. **Missing data is never read as clear.** This is enforced by guarded NAF, explicit `missing`
   status and `info_needed`.
4. **Hazards to people are never explained away.** If the camera sees a person, the person is
   treated as present, whatever the BN says.
5. **Overrides are vetoed by hard rules** (r48, r49, r57, r58). A supervisor cannot order PROCEED
   through a person, past a pet with right-of-way, or into an occupied narrow passage. Overrides
   that make the robot safer (WAIT) are always accepted.
6. **The stair landing is never entered.** It is a NoGoZone in the ontology, has no `clear` fact in
   PDDL, and is a closed state in the MDP.
7. **Transparency.** Every decision names its rules, axioms, probabilities with thresholds, MDP
   advice, fuzzy rules, plan status, missing information and resolved conflicts. The rubric in §14
   checks this automatically.
8. **Labelled assumptions and data.** A1–A11 and EA-1 to EA-13; SYNTHETIC in file names and headers.

**What a real deployment would need:**

- a certified safety controller and safety-rated sensors with protective fields, which stop the
  robot independently of any software layer;
- a hardware emergency stop that residents can reach;
- a formal risk assessment and verification against ISO 13482 and ISO 12100, including validation
  of every assumption on real sensor logs from real homes;
- a data-protection review of person tracking in a private home, and the residents' informed
  consent.

RoboMind could at most sit *above* such a system, as an explainable planning and advisory layer.

---

## Appendix A — Architecture and how to reproduce

```powershell
.\.venv\Scripts\python.exe scripts\check_env.py           # environment self-check
.\.venv\Scripts\python.exe scripts\run_scenarios.py       # 10 scenarios → runs/, results/scenarios/
.\.venv\Scripts\python.exe scripts\mdp_experiments.py     # MDP extension → results/mdp/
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

The ontology keeps the open world where it is safe. For example, a TransitZone is a household
profile ("people pass through but do not stay"), not a statement that no person is present, which is
why `ontology_vs_observation` resolves in favour of the observation. Details:
[`docs/cwa_vs_owa.md`](../cwa_vs_owa.md).

## Appendix C — Limitations

- All data is synthetic, and the expert labels are drafts written by the developers. Three
  scenario details were adjusted, and one rule (r62) added, after checks failed (§14.1). The one
  seeded failure (S08 at seed 5, §14.2) was left as it is.
- Labels are fixed to ticks. When sensor noise changes the robot's speed, it reaches the labelled
  situation a tick earlier or later; a label written as a ground-truth condition ("whenever a
  person is within 1.5 m on the path") would be more robust.
- The rules have no hysteresis: a reading near a threshold (for example the 4 m narrow-passage
  look-ahead) can make the decision flicker between ticks (the S10 start-cell change in §14.1).
  In S08 a robot that has stopped for the toddler moves on at 0.5 m/s when a noisy camera reading
  lands just above 1.5 m. This happened on 2 of 15 ticks with a person really within 1.5 m (§14.2).
- The BN corroborates direct evidence but rarely decides on its own (§14.3), and
  `collision_risk_high` is computed but not used by any rule.
- STRIPS battery levels are a coarse 3 % discretisation. Numeric PDDL (ENHSP, Metric-FF) would be
  more faithful.
- Membership functions and thresholds are engineering assumptions, not tuned on braking data.
- The MDP's detour probabilities and rewards are expert assumptions, and only moves are stochastic
  (§15).
- A supervisor "proceed" override is accepted while a camera–LiDAR conflict is still open, as
  long as no hard rule vetoes it (for example S08 at tick 3, with the toddler about 2 m ahead). The
  speed stays capped at the reduced ceiling (0.5 m/s), but the override is in effect treated as
  the requested confirmation. A stricter policy would demand an explicit confirmation of the
  conflict first.
- The arbiter detects conflicts one tick at a time. A camera–LiDAR conflict is not carried across
  a missed detection, even though the hazard itself is (r56).
- A wet floor that nobody reported is only partly caught, through repeated wheel slip (r60, §14.4).
- Ticks take hundreds of milliseconds, so this is not a real-time system.

## Appendix D — References

The full list, with what each source is used for, is in [`docs/sources.md`](../sources.md).

**Standards** (qualitative principles only; no numbers taken):

- ISO 13482:2014, safety requirements for personal care robots.
- ISO 12100:2010, risk assessment and risk reduction.
- IEEE Std 1872-2015, ontologies for robotics and automation.

**Textbooks:**

- Russell & Norvig, *AIMA*, 4th ed., 2021.
- Siegwart, Nourbakhsh & Scaramuzza, *Introduction to Autonomous Mobile Robots*, 2nd ed., 2011.
- Koller & Friedman, *Probabilistic Graphical Models*, 2009.
- Brachman & Levesque, *Knowledge Representation and Reasoning*, 2004.
- Baader et al., *An Introduction to Description Logic*, 2017.
- Bratko, *Prolog Programming for AI*, 4th ed., 2012.
- Ghallab, Nau & Traverso, *Automated Planning*, 2004.
- Puterman, *Markov Decision Processes*, 1994 (MDP extension).

**Papers:**

- Zadeh 1965.
- Mamdani & Assilian 1975.
- Prestes et al. 2013.
- Tenorth & Beetz 2013.
- Bellman, "A Markovian decision process", *J. Mathematics and Mechanics* 6(5), 1957 (MDP extension).

**Software:** pgmpy, scikit-fuzzy, owlready2, HermiT, pyperplan, SWI-Prolog and rdflib, each
cited in `docs/sources.md`.
