# Fuzzy safe-speed controller — design and justification

*(Assignment constraint C6, report question 9. Code: `robomind/control/fuzzy_speed.py`;
evidence: `results/fuzzy/fuzzy_report.md`.)*

## Why fuzzy logic for speed

Safe speed is a continuous function of continuous quantities whose categories have no sharp
edge: a person 2.1 m away is not fundamentally safer than one 1.9 m away. A crisp threshold
controller makes the robot jump between speeds at arbitrary lines (1.5 → 0.8 m/s when the
wet-floor belief crosses 0.5), which is jerky and easy to game by sensor noise near a
threshold. Fuzzy rules give a smooth, explainable speed and name the rules that produced it.

## Inputs, outputs and membership functions

| Variable | Universe | Terms (shape, parameters) | Justification |
|---|---|---|---|
| obstacle_distance | 0–10 m (LiDAR range) | near trap(0,0,1.0,2.5); medium tri(1.5,3.5,6); far trap(4.5,7,10,10) | Stopping distance at nominal speed is 1.26 m (A3–A5), so a gap ≤ 1.0 m is unambiguously "near"; by 2.5 m (stopping distance + ~1.2 m margin) nothing is "near". "far" begins near the 5 m caution distance of G2 and is complete at 7 m (≈ 5.8 s of travel at nominal speed). |
| floor_slip | 0–1 = P(FloorWet) from the Bayesian network | dry trap(0,0,0.15,0.4); damp tri(0.2,0.5,0.8); wet trap(0.6,0.85,1,1) | The input is a *belief*, so the dry/wet crossover sits around 0.5 where the rule layer's threshold is; "damp" represents genuine uncertainty and still slows the robot. Chaining BN → fuzzy is how the diagnosis layer influences control. |
| payload | 0–100 kg (max payload A6) | light trap(0,0,20,40); medium tri(25,50,75); heavy trap(60,80,100,100) | "heavy" has membership 0.5 at 70 kg, the heavy-load assumption A6 used by the rules; braking distance grows with mass. |
| safe_speed (output) | 0–1.5 m/s (max speed A3) | stop trap(0,0,0.05,0.2); creep tri(0.1,0.3,0.5); slow tri(0.5,0.8,1.1); cruise tri(1.0,1.2,1.4); fast trap(1.3,1.45,1.5,1.5) | Peaks match the rule layer's speed ceilings (A8): creep 0.3, reduced 0.8, nominal 1.2. Interior output sets are **symmetric**, so the centroid of a single clipped set does not drift with firing strength (an earlier asymmetric "slow" set made speed slightly *decrease* with distance; the monotonicity test caught it). |

Inference: Mamdani, min for AND, max for OR, max aggregation, centroid defuzzification.
14 rules (F1–F14) — see the rule table in `results/fuzzy/fuzzy_report.md`.

## Properties checked by tests (`tests/test_fuzzy.py`)

- speed is monotone non-decreasing in obstacle distance;
- wet floor and heavy load each reduce speed;
- for every distance 0.5–10 m and every floor condition, the resulting stopping distance
  `v·0.3 + v²/1.6` fits inside the gap (physical safety check);
- around the crisp thresholds (1.9 vs 2.1 m) the fuzzy output changes smoothly.

## Where fuzzy differs from the crisp rule (from `results/fuzzy/fuzzy_report.md`)

- **At the crisp stop line** (1.9 m vs 2.1 m): crisp jumps 0 → 0.8 m/s; fuzzy moves 0.52 → 0.63
  m/s, and its stopping distance (0.33–0.44 m) still fits easily in the gap.
- **At the caution line** (4.9 vs 5.1 m): crisp jumps 0.8 → 1.5 m/s; fuzzy rises gradually.
- **At the wet-belief threshold** (P = 0.45 vs 0.55): crisp jumps 1.5 → 0.8 m/s; fuzzy gives 0.80
  for both — "probably dry" and "probably wet" are both treated as damp.
- **Medium distance on a wet floor**: crisp 0.8 m/s, fuzzy 0.3 m/s — the crisp rule cannot
  combine two moderate risks into a stronger reduction; the fuzzy rules F5/F6 can.

## Limitations

- Centroid defuzzification never outputs exactly 0 (a fully fired "stop" gives 0.07 m/s).
  Hard stops therefore come from the Prolog rule layer (r32/r33), and the arbiter takes
  `min(fuzzy speed, rule ceiling)`.
- Membership parameters are engineering assumptions, not tuned on real braking data.
- A missing distance reading is replaced by a conservative 2.0 m (and flagged), which can be
  over-cautious; the rule layer additionally forces creep speed when a detector is missing.
