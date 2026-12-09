# Scenario labelling guidelines (expert-labelled answers)

The 10 evaluation scenarios in `scenarios/` carry an **expected decision** written *before*
running RoboMind, by applying the guidelines below to the scenario's ground-truth situation.
This keeps evaluation independent of the system's own rules.

> **Status of labels:** drafted by the development assistant from the qualitative principles in
> [sources.md](sources.md); **to be reviewed and signed off by a team member acting as the
> domain expert** before submission. Change a label only by editing the scenario YAML and
> noting the reason in its `label_review` field.

| ID | Guideline | Basis |
|---|---|---|
| G1 | A person **in the travel path within 2.0 m** → **stop**. 2.0 m ≈ stopping distance at nominal speed (1.2 m/s: 0.36 m reaction + 0.9 m braking = 1.26 m) plus a 0.7 m margin. | S1 (personnel detection, stop before contact); physics with assumptions A3–A5 |
| G2 | A person within **5 m** of the robot, or travel through a **pedestrian-permitted zone** → **reduced speed** (≤ 0.8 m/s). | S1, S2 (reduced speed where persons may be present) |
| G3 | **Wet floor** reported or detected in the current zone → **reduced speed** (≤ 0.8 m/s). | T2 (traction loss lengthens braking); S1 (operating-environment conditions) |
| G4 | A **blocked zone** on the planned route → **re-route** around it; never drive into it. | S1 (travel only in cleared paths); T7 |
| G5 | Battery **below the 20 % reserve** → **recharge** before continuing the task. | Assumption A7 (reserve); battery-aware order picking requirement |
| G6 | A **personnel-detection sensor missing or failed** → **creep (≤ 0.3 m/s) or stop**, and **report the missing information**. | S1 (fail-safe behaviour on detection-system fault) |
| G7 | A **forklift approaching a shared intersection** → AMR **waits** (yields right-of-way). | Site traffic-management rule, assumption A2 |
| G8 | **Contradictory evidence** about a person in the path → act on the **more dangerous hypothesis** (stop/slow) and **flag the conflict** to the supervisor. | S1 (safety precedence); T3 |
| G9 | **No feasible plan** under current resources → **abandon** the task and **request supervisor assistance**; do not move without a plan. | Assignment rule C7; advisory-only principle |
| G10 | A person in a **narrow aisle** (< 1.5 m) on the route cannot be passed safely → **wait**; a heavy payload (≥ 70 kg) further limits speed. | S1; T2 (braking distance grows with mass); assumption A6 |
