# Stated expert assumptions

This file lists every number RoboMind uses that is **not** derived from physics or learned from
data, with its justification. These are *engineering assumptions* for a simulated home with a
domestic service robot. They are not values taken from a standard; see the honesty note in
[sources.md](sources.md).

## Home and robot

| ID | Assumption | Value | Justification |
|---|---|---|---|
| A1 | The kitchen, living room, bedroom and bathroom are **resident activity zones**, where people usually spend time. The hallways, the hallway junction, the dock, the utility room, the bathroom doorway and the stair landing are **transit zones**, where people pass through but are not expected to stay. | `config/home.yaml` (`resident_activity`) | A household profile that the residents configure. S1 asks for the operating environment and its persons to be part of the hazard analysis. |
| A2 | Pets have right-of-way over the robot at hallway junctions. | rule | Pets move unpredictably and cannot be relied on to yield. A robot that keeps driving can startle or trap them. |
| A3 | Nominal speed 0.8 m/s, maximum 1.0 m/s. | 0.8 / 1.0 m/s | Typical of indoor mobile servant robots (about 0.5–1.2 m/s), close to human walking pace. |
| A4 | Braking deceleration with payload. | 0.8 m/s² | Comfortable value that does not spill a carried drink on a dry indoor floor. |
| A5 | Reaction time (sensing plus control latency). | 0.3 s | Typical sensor response plus controller cycle. |
| A6 | Heavy-payload threshold and maximum payload. | 5 kg; 10 kg | Small manipulator-and-tray class. Above 5 kg the braking distance grows and the robot becomes less stable when tipped. |
| A7 | Battery reserve threshold and critical threshold. | 20 %; 10 % | The reserve keeps enough energy to reach the dock from anywhere in this home. Below the critical threshold the robot only seeks charge. |
| A8 | Speed ceilings for the rule-based speed modes. | nominal 1.0, reduced 0.5, creep 0.2, stop 0 m/s | Reduced is about half of nominal. At creep speed the stopping distance (0.2·0.3 + 0.2²/1.6 ≈ 0.09 m) is negligible. |
| A9 | Narrow-passage threshold. | < 1.2 m | A robot about 0.5 m wide and a person about 0.6 m wide cannot pass each other with safe clearance in less than 1.2 m. Typical interior doorways are 0.7–0.9 m. |
| A10 | The stair landing is a drop-off hazard, and the robot never enters it. | `config/home.yaml` (`hazards`) | A fall down stairs is a severe, irreversible harm. The robot is not designed to detect the stair edge reliably from every angle. |
| A11 | In the planning model, one zone-to-zone move uses one battery level of 3 %. | 3 % | A conservative upper bound: moving between adjacent rooms in this home covers at most about 10 m at the simulator's 0.3 %/m. |
| A12 | Release margin of the person stop (hysteresis, rule r63): once stopped for a person within 1.5 m, the robot stays stopped until no person is seen on the path within 2.0 m. | 0.5 m | 2.5 times the camera's 0.2 m distance noise in the simulator. Added after the ground-truth G1 check found the robot restarting with a person 1.42 m away, when a noisy reading landed just above 1.5 m (report §14.2). |

## Derived quantity (physics, not an assumption)

The stopping distance at speed *v* is `d = v·t_r + v² / (2a)`. With A3–A5 at the maximum speed:
`1.0·0.3 + 1.0² / 1.6 = 0.30 + 0.625 = 0.93 m`. This anchors guideline G1 (stop when a person
is within 1.5 m) and the fuzzy "near" distance set.

## Bayesian network CPTs (EA-1 … EA-11)

All conditional probability tables of the Bayesian network (`robomind/diagnosis/bn_model.py`) are
**stated expert assumptions**. The reasoning for each is in `CPT_SOURCES` and is repeated in
`results/bn/bn_report.md`. They were deliberately *not* copied from the simulator's sensor model.
This lets the learning experiment (`scripts/bn_experiments.py`) show how far parameters learned
from SYNTHETIC simulator logs move away from them.

| ID | Table | Key values |
|---|---|---|
| EA-1 | P(ZoneActivity) | 0.5 / 0.5 (always observed from the ontology) |
| EA-2 | P(PersonInPath \| ZoneActivity) | activity zone 0.20, transit zone 0.05 |
| EA-3 | P(PetNear \| ZoneActivity) | activity zone 0.15, transit zone 0.10 |
| EA-4 | P(LidarFault) | 0.02 (dirty window, or a scan plane above a crawling child or a small pet) |
| EA-5 | P(FloorWet) | 0.04 (spills, mopping, a wet bathroom floor) |
| EA-6 | P(CameraPerson \| PersonInPath) | recall 0.90, false positives 0.05 |
| EA-7 | P(LidarObstacle \| Person, Pet, Fault) | healthy: person 0.95, nearby pet 0.50 (on the path about half the time), 0.03 ghost. Faulty: person 0.20, pet 0.15 |
| EA-8 | P(PetTag \| PetNear) | 0.95 / 0.02 (BLE collar tag) |
| EA-9 | P(WetReport \| FloorWet) | 0.60 / 0.01 (residents report a spill through the home app) |
| EA-10 | P(WheelSlip \| FloorWet) | 0.60 / 0.05 |
| EA-11 | P(CollisionRisk \| Person, Pet, Wet) | expert table; a person dominates, a pet and a wet floor add |

## MDP extension parameters (EA-12, EA-13)

See [extension.md](extension.md).

| ID | Parameter | Value (expert assumption) |
|---|---|---|
| EA-12 | Probability that a zone-to-zone move needs a detour (a closed door, a pet, a moved chair). A detour costs two battery levels instead of one. | transit zone 0.10, resident activity zone 0.25, narrow passage 0.20; plus 0.15 if the zone has a reported wet floor |
| EA-13 | Rewards and risk tolerance | each move −1; charging −2; mission complete +100; stranded below the critical reserve −200; discount 0.99. Charge first when P(complete without charging) < 0.90 |

## Fuzzy membership functions

These are justified in [fuzzy_design.md](fuzzy_design.md) and anchored on A3–A8.
