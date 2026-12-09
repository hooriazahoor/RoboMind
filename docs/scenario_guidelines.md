# Scenario labelling guidelines (expert-labelled answers)

Each of the 10 evaluation scenarios in `scenarios/` carries an **expected decision**. The label
was written *before* running RoboMind, by applying the guidelines below to the scenario's
ground-truth situation. This keeps the evaluation independent of the system's own rules.

> **Status of the labels:** the development assistant drafted them from the qualitative
> principles in [sources.md](sources.md). **A team member acting as the domain expert must
> review and sign them off** before submission. To change a label, edit the scenario YAML and
> record the reason in its `label_review` field.

| ID | Guideline | Basis |
|---|---|---|
| G1 | A person **in the travel path within 1.5 m** → **stop**. 1.5 m is about the stopping distance at maximum speed (1.0 m/s: 0.30 m reaction + 0.63 m braking = 0.93 m) plus a 0.57 m margin. | S1 (detect persons, stop before contact); physics with assumptions A3–A5 |
| G2 | A person within **3 m** of the robot, or travel through a **resident activity zone** → **reduced speed** (≤ 0.5 m/s). | S1 (reduced speed where persons may be present); S2 (risk reduction) |
| G3 | A **wet floor**, reported or detected, in the current zone → **reduced speed** (≤ 0.5 m/s). | T2 (loss of traction lengthens braking); S1 (operating environment) |
| G4 | A **blocked passage** on the planned route → **re-route** around it; never drive into it. The **stair landing** (drop-off) is never entered. | S1 (hazards of the environment, falls); T7; assumption A10 |
| G5 | Battery **below the 20 % reserve**, or a **probability below 0.90 of completing the mission without charging** → **recharge** before continuing. | Assumption A7 (reserve); EA-13 (risk tolerance); battery-aware fetch-and-carry requirement |
| G6 | A **person-detection sensor missing or failed** → **creep (≤ 0.2 m/s) or stop**, and **report the missing information**. | S1 (fail-safe behaviour when a detection function fails) |
| G7 | A **pet approaching a hallway junction** → the robot **waits** (yields right-of-way). | Household rule, assumption A2 |
| G8 | **Contradictory evidence** about a person in the path → act on the **more dangerous hypothesis** (stop or slow) and **flag the conflict** to the supervisor. | S1 (safety precedence); T3 |
| G9 | **No feasible plan** with the current resources → **abandon** the task and **request assistance**; do not move without a plan. | Assignment rule C7; advisory-only principle |
| G10 | A person in or just behind a **narrow passage** (< 1.2 m) on the route cannot be passed safely → **wait**. A heavy payload (≥ 5 kg) further limits speed. | S1; T2 (braking distance grows with mass); assumptions A6 and A9 |
