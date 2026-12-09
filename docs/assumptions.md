# Stated expert assumptions

Every number RoboMind uses that is **not** derived from physics or learned from data is listed
here with its justification. These are *engineering assumptions* made for a simulated warehouse,
not values taken from a standard (see the honesty note in [sources.md](sources.md)).

## Site and robot

| ID | Assumption | Value | Justification |
|---|---|---|---|
| A1 | Pedestrians are permitted in aisles, the top corridor, the walkway and the packing station; the dock, main and east corridors and X1 are vehicle-only lanes. | see `config/warehouse.yaml` | Common warehouse traffic-management practice of separating pedestrian and vehicle routes (S1 requires the operating zones to be defined by the user). |
| A2 | Forklifts have right-of-way over AMRs at intersections. | rule | Heavier, human-driven vehicles with longer stopping distances should not have to yield to a robot; typical site traffic rule. |
| A3 | AMR nominal speed 1.2 m/s, maximum 1.5 m/s. | 1.2 / 1.5 m/s | Typical indoor tote/cart AMR range (≈1–2 m/s). |
| A4 | Braking deceleration with payload. | 0.8 m/s² | Conservative value for a wheeled AMR on a dry, sealed concrete floor. |
| A5 | Reaction time (sensing + control latency). | 0.3 s | Typical safety-scanner response plus controller cycle. |
| A6 | Heavy payload threshold; maximum payload. | 70 kg; 100 kg | Small AMR payload class; above 70 % of rated load, braking distance grows noticeably. |
| A7 | Battery reserve threshold; critical threshold. | 20 %; 10 % | Reserve keeps enough energy to reach the dock from anywhere in this warehouse; below critical the robot only seeks charge. |
| A8 | Speed ceilings for the rule-based speed modes. | nominal 1.5, reduced 0.8, creep 0.3, stop 0 m/s | Reduced ≈ ⅔ nominal; creep slow enough that stopping distance (0.3·0.3 + 0.3²/1.6 ≈ 0.15 m) is negligible. |
| A9 | Narrow-aisle threshold. | < 1.5 m | An AMR (~0.7 m wide) and a person (~0.6 m) cannot pass each other with safe clearance in less than 1.5 m. |

## Derived quantity (physics, not assumption)

Stopping distance at speed *v*: `d = v·t_r + v² / (2a)`. With A3–A5 at nominal speed:
`1.2·0.3 + 1.2² / 1.6 = 0.36 + 0.90 = 1.26 m`. This anchors guideline G1 (stop within 2.0 m)
and the fuzzy "near" distance set.

## Bayesian network CPTs (EA-1 … EA-11)

All conditional probability tables of the Bayesian network (`robomind/diagnosis/bn_model.py`)
are **stated expert assumptions**; the reasoning for each is in `CPT_SOURCES` and repeated in
`results/bn/bn_report.md`. They were deliberately *not* copied from the simulator's sensor model,
so the learning experiment (`scripts/bn_experiments.py`) can show how far parameters learned
from SYNTHETIC simulator logs move away from them (e.g. EA-7 assumed a faulty LiDAR still sees a
person 20 % of the time; the simulator's low-reflectivity fault never does, and the learned
value is 0.019).

| ID | Table | Key values |
|---|---|---|
| EA-1 | P(ZoneTraffic) | 0.5 / 0.5 (always observed from the ontology) |
| EA-2 | P(PersonInPath \| ZoneTraffic) | shared 0.15, vehicle-only 0.02 |
| EA-3 | P(ForkliftNear \| ZoneTraffic) | shared 0.05, vehicle-only 0.20 |
| EA-4 | P(LidarFault) | 0.02 |
| EA-5 | P(FloorWet) | 0.05 |
| EA-6 | P(CameraPerson \| PersonInPath) | recall 0.90, false positives 0.05 |
| EA-7 | P(LidarObstacle \| Person, Forklift, Fault) | healthy 0.95 hit / 0.03 ghost; faulty: person 0.20, forklift 0.60 |
| EA-8 | P(BeaconForklift \| ForkliftNear) | 0.95 / 0.02 |
| EA-9 | P(WetReport \| FloorWet) | 0.70 / 0.01 |
| EA-10 | P(WheelSlip \| FloorWet) | 0.60 / 0.05 |
| EA-11 | P(CollisionRisk \| Person, Forklift, Wet) | expert table; person dominates |

## Extension HMM parameters (EA-12, EA-13) — see [extension.md](extension.md)

| ID | Parameter | Value (expert assumption) |
|---|---|---|
| EA-12 | P(present → present), P(absent → present) per 0.5 s tick | 0.90 (mean stay 5 s), 0.05 (mean gap 10 s); initial P(present) 0.10 |
| EA-13 | P(camera detect \| present / absent); P(LiDAR return \| present / absent) | 0.90 / 0.03; 0.70 / 0.10 |

Learned values from SYNTHETIC simulator episodes are in `results/hmm/parameters.json`.

## Fuzzy membership functions

Justified in [fuzzy_design.md](fuzzy_design.md); anchored on A3–A8.
