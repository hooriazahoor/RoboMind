# Fuzzy safe-speed controller: design and justification

*(Assignment constraint C6, report question 9. Code: `robomind/control/fuzzy_speed.py`;
evidence: `results/fuzzy/fuzzy_report.md`.)*

## Why fuzzy logic for speed

Safe speed is a continuous function of continuous quantities, and their categories have no sharp
edge. A person 1.3 m away is not fundamentally safer than one 1.1 m away. A crisp threshold
controller makes the robot jump between speeds at arbitrary lines, for example from 1.0 to 0.5 m/s
when the wet-floor belief crosses 0.5. That is jerky, and sensor noise near a threshold can
trigger it. In a home this also matters for comfort: a robot carrying a cup of tea should not
lurch. Fuzzy rules give a smooth, explainable speed and name the rules that produced it.

## Inputs, outputs and membership functions

| Variable | Universe | Terms (shape, parameters) | Justification |
|---|---|---|---|
| obstacle_distance | 0–8 m (LiDAR range) | near trap(0,0,0.6,1.5); medium tri(1.0,2.0,3.5); far trap(2.5,4,8,8) | The stopping distance at the 1.0 m/s maximum speed is 0.93 m (A3–A5), so a gap of 0.6 m or less is unambiguously "near". By 1.5 m, the G1 person-stop distance, nothing is "near". "far" begins at the 3 m caution distance region of G2 and is complete at 4 m (5 s of travel at nominal speed). |
| floor_slip | 0–1 = P(FloorWet) from the Bayesian network | dry trap(0,0,0.15,0.4); damp tri(0.2,0.5,0.8); wet trap(0.6,0.85,1,1) | The input is a *belief*, so the dry/wet crossover sits around 0.5, where the rule layer's threshold is. "damp" represents genuine uncertainty and still slows the robot. Chaining BN → fuzzy is how the diagnosis layer influences control. |
| payload | 0–10 kg (maximum payload, A6) | light trap(0,0,1.5,3); medium tri(2,4,6); heavy trap(4,6,10,10) | "heavy" has membership 0.5 at 5 kg, the heavy-load assumption A6 that the rules use. A mug (0.4 kg) is light; a laundry basket (6 kg) is heavy. Braking distance and tipping risk grow with mass. |
| safe_speed (output) | 0–1.0 m/s (maximum speed, A3) | stop trap(0,0,0.03,0.12); creep tri(0.08,0.2,0.32); slow tri(0.3,0.5,0.7); cruise tri(0.65,0.8,0.95); fast trap(0.88,0.97,1,1) | The peaks match the rule layer's speed ceilings (A8): creep 0.2, reduced 0.5, nominal 0.8. The interior output sets are **symmetric**, so the centroid of a single clipped set does not drift with firing strength. An asymmetric set would let the speed slightly *decrease* with distance, which the monotonicity test would catch. |

Inference is Mamdani: min for AND, max for OR, max aggregation and centroid defuzzification.
There are 14 rules (F1–F14); the rule table is in `results/fuzzy/fuzzy_report.md`.

## Properties checked by tests (`tests/test_fuzzy.py`)

- Speed is monotone non-decreasing in obstacle distance (0–8 m in 0.25 m steps).
- A wet floor and a heavy load each reduce speed.
- For every distance from 0.3 to 8 m and every floor condition with a 5 kg load, the resulting
  stopping distance `v·0.3 + v²/1.6` fits inside the gap. This is a physical safety check.
- Around the crisp stop line (1.1 vs 1.3 m), the fuzzy output changes smoothly.

## Where fuzzy differs from the crisp rule (from `results/fuzzy/fuzzy_report.md`)

- **At the crisp stop line** (1.1 m vs 1.3 m): crisp jumps from 0 to 0.5 m/s. Fuzzy moves from
  0.26 to 0.41 m/s, and its stopping distance (0.12–0.23 m) still fits easily in the gap.
- **At the caution line** (2.9 vs 3.1 m): crisp jumps from 0.5 to 1.0 m/s. Fuzzy rises gradually,
  from 0.58 to 0.64 m/s.
- **At the wet-belief threshold** (P = 0.45 vs 0.55): crisp jumps from 1.0 to 0.5 m/s. Fuzzy gives
  0.50 for both, because "probably dry" and "probably wet" are both treated as damp.
- **At the heavy-load threshold** (4.8 vs 5.2 kg): crisp jumps from 1.0 to 0.5 m/s. Fuzzy moves
  from 0.65 to 0.61 m/s.
- **Medium distance on a wet floor**: crisp gives 0.5 m/s and fuzzy gives 0.2 m/s. The crisp
  rule cannot combine two moderate risks into a stronger reduction; fuzzy rules F5 and F6 can.

## Limitations

- Centroid defuzzification never outputs exactly 0: a fully fired "stop" gives about 0.045 m/s.
  Hard stops therefore come from the Prolog rule layer (r32/r33), and the arbiter takes
  `min(fuzzy speed, rule ceiling)`.
- The membership parameters are engineering assumptions, not tuned on real braking data.
- A missing distance reading is replaced by a conservative 1.2 m and flagged, which can be
  over-cautious. A missing payload reading is replaced by the 10 kg maximum. The rule layer also
  forces creep speed when a detector is missing.
