# Team demonstration: walkthrough (about 15 minutes)

Goal: show that every layer is real, connected and explainable, that missing or contradictory
evidence is handled safely, and that the system is advisory only. Each step names the presenter
role. Assign one team member per layer, so that every member speaks about their own part.

All numbers below are what the current code produces with seed 42 (`runs/<ID>.json`,
`results/scenarios/scenario_results.md`). If you change the code, re-run the scenarios and check
them again before the demo.

## Before the demo (5 minutes beforehand)

```powershell
.\.venv\Scripts\python.exe scripts\check_env.py          # all 12 checks OK
.\.venv\Scripts\python.exe scripts\run_scenarios.py      # 10/10 PASS, regenerates runs/
cd dashboard; npm run build; cd ..
.\.venv\Scripts\python.exe -m uvicorn robomind.api.app:app --port 8000
```

Open <http://127.0.0.1:8000>. Also open Protégé with `ontology/robomind.owl` and run HermiT once, so
that the classifier is warm. Keep `results/evaluation/evaluation_report.md` open in a tab.

## 1. Framing (1 min): team lead

- Point at the **ADVISORY ONLY** banner. RoboMind recommends and the supervisor decides. It is
  simulation only, with no hardware interface. A real deployment would need an emergency stop,
  certified safety hardware and a formal safety assessment (for example against ISO 13482).
- The robot is a **domestic service robot** (`dsr1`) that fetches and carries household items
  (a tea mug, a medicine box, a laundry basket) for the residents of a single-storey home.
- Show the architecture diagram (`docs/diagrams/architecture.png`): six required layers plus the
  MDP extension, all feeding one decision.
- Read the header numbers, which come from the backend: 100 OWL classes, 23 inferred classifications,
  9 SPARQL competency questions, 62 Prolog rules, 11 BN nodes, 14 fuzzy rules, MDP extension.

## 2. Ontology in Protégé (2 min): ontology owner

- Show the asserted class tree, then switch to *Inferred* after running HermiT. `LidarFault` and
  `CameraFault` appear under **SafetyCriticalFault**, and `NoGoZone` under **HazardousZone**.
- Select individual `D_BATH` (the bathroom doorway) and show the inferred type **NarrowPassage**.
  Click "?" to show the explanation: `hasWidth 0.8` + `NarrowPassage ≡ Zone ⊓ ∃hasWidth.float[< 1.2]`.
- `STAIRS` is inferred to be a **NoGoZone** from its `DropOff` hazard, which is why the planner
  never routes through it.
- Optional: add `test_bot : Robot, Human` and show the inconsistency. Undo without saving.

## 3. Nominal run, S01 (1 min): integration owner

- Select **S01** (bring the tea mug to the resident), then press **Run to end**. Every tick is
  PROCEED at 0.96 m/s: the nominal ceiling is 1.0 m/s and the fuzzy controller proposes 0.96.
- In the **Rules & proof** tab, r47 ← r21 (default: no exception applies). Point out that the default
  conclusion holds only because no exception is provable (negation as failure).

## 4. Defaults and exceptions, S03 wet floor (1.5 min): rules owner

- Run **S03** (a reported spill in the west hallway). The robot slows to 0.5 m/s.
- **Why not nominal?** r23 (wet-floor exception) ← r16 (KG hazard report). Show the proof tree.
- In the **Ontology** tab, HALL_W is a HazardousZone (HermiT-inferred), with the mitigation from the KG.
- In the **Fuzzy** tab, the fuzzy controller proposes a speed, and the arbiter applies min(fuzzy, rule
  ceiling). Move the what-if sliders to show the graded response, compared with a crisp threshold.

## 5. Contradictory sensors, S08 (2.5 min): Bayesian network owner + rules owner

- Run **S08**, step by step (Step ▸). The camera sees a crawling toddler in the west hallway; the
  LiDAR (people-blind fault) reports a clear path.
- From tick 0 the decision panel lists three conflicts, each with its resolution:
  - **bn_vs_camera_rule**: the BN rates the camera a probable false positive, P(PersonInPath) = 0.06;
  - **camera_vs_lidar**;
  - **ontology_vs_observation**: a person seen in a TransitZone, where people are not expected.

  The resolution is the same each time: the dangerous hypothesis is kept (r3 treats the person as
  present), and supervisor confirmation is requested.
- From tick 1 the robot is at reduced speed, 0.5 m/s (r46 ← r29 ← r22 ← r19 ← r11).
- At **tick 5** the camera misses the toddler and the BN drops to P = 0.0004. The robot stays at
  0.5 m/s because of **r56 (persistence)**: a person seen on the path in the last 3 ticks is assumed
  still there, at the remembered 1.78 m. The remembered distance also feeds the fuzzy controller.
- At tick 6 the toddler is 1.25 m away, so the robot STOPs (r41 ← r32 ← r11 ← r3).
- In the **Bayesian net** tab, the what-if panel shows explaining away. Set CameraPerson=yes and
  LidarObstacle=no, and P(LidarFault) rises.

## 6. Missing evidence, S06 LiDAR dropout (1 min): rules owner

- Run **S06**. From tick 2 the LiDAR status is *missing*. The robot creeps at 0.2 m/s
  (r27 ← r8 ← r2), and the panel says **Information needed: lidar**.
- The key sentence: "No obstacle detected" is not "no obstacle present". Rule r6 only concludes that
  the path is clear if both detectors work (guarded negation as failure). See `docs/cwa_vs_owa.md`.
- Live what-if: in S01, tick the **camera** or **pet_tag** dropout box and press Step. The decision
  changes immediately, and the panel names the information needed.

## 7. Pet right-of-way, S07 (1 min): rules owner

- Run **S07**. A dog trots towards hallway junction J1, which the robot is about to enter.
- At tick 3 the collar tag misses the dog for one reading, but **r62** (pet persistence) keeps its
  right-of-way from the reading 1 tick earlier, so the robot WAITs (r42 ← r62). At tick 4 the tag sees
  the dog again (r42 ← r34). From tick 5 the dog has passed and the robot proceeds.
- Be ready to explain why r62 exists: it was added after S07 failed during the migration (see the
  report, §14).

## 8. Planning, resources and the MDP extension, S05 / S09 (2 min): planning owner + extension owner

- **S05** (battery 32 %, medicine box from the bathroom). The PDDL planner finds a valid plan with no
  charging stop. The **MDP** tab shows why that plan is risky: under the stochastic move model,
  P(complete without charging) = 0.26, below the 0.9 threshold, and the optimal policy charges first.
  r59 and r61 fire, the plan is regenerated in charge-first mode, and the action is RECHARGE.
  Show the **Plan** tab (two validated segments) and the battery-sweep figure.
- **S09** (12 %, charging dock out of service). The planner proves the problem unsolvable, so the plan
  status is *impossible*, the MDP advice is *infeasible* (P = 0), and the action is ABANDON with a
  request for supervisor assistance (r40).
- Mention `results/planning/planning_report.md`: removing the charger (p03 → p04) turns a valid plan
  into a proven-unsolvable problem.

## 9. Supervisor override and veto, S10 (1 min): integration owner

- Select **S10** (a 6 kg laundry basket, a resident just inside the bathroom behind the 0.8 m doorway).
  Set the override to **proceed** and press Step.
- Result: WAIT, with "Supervisor override proceed: REJECTED by a hard safety rule" (r58: the robot must
  yield at an occupied narrow passage). The override is non-monotonic revision with safety vetoes.

## 10. Knowledge graph and evaluation (1.5 min): KG owner + evaluation owner

- In the **Knowledge graph** tab, run CQ1 (hazardous zones and their mitigations) and CQ9 (the decision
  log written by the pipeline).
- In the **Evaluation** tab, 10/10 scenarios meet the expert labels. Then show
  `results/evaluation/evaluation_report.md`: the robustness over 5 more seeds, 49 / 50 seeded runs passing (S08 at seed 5
  fails only "conflict flagged", because the camera missed the toddler for a tick), the ablation (every
  layer is needed for at least one scenario), the probe of an unreported wet floor, and the
  explanation rubric (11 / 11 on 76 decisions).
- Be honest about the BN finding: it decides one labelled tick (S02 at tick 7, through r4) and
  otherwise corroborates direct evidence. It does not catch the unreported wet floor (P ≤ 0.168).

## Likely questions: have these files ready

| Question | Show |
|---|---|
| "Where is the inferred classification?" | Protégé Inferred view; `ontology/reasoner_output/reasoner_report.md` |
| "Show a backtracking trace." | `docs/evidence/prolog_trace.txt` |
| "Where do the probabilities come from?" | `docs/assumptions.md` EA-1..EA-13; `robomind/diagnosis/bn_model.py` CPT_SOURCES |
| "Why an MDP and not just the planner?" | `docs/extension.md`; `results/mdp/mdp_report.md` (the 32 % plan completes only 26 % of the time) |
| "What if the plan becomes impossible?" | S09; `planning/problems/p04*.pddl` |
| "Is the data real?" | No. It is SYNTHETIC: simulator logs, labelled as synthetic in file names and headers |
| "Could this drive a real robot?" | No. Advisory only; see the safety section in the report |
