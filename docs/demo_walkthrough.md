# Team demonstration — walkthrough (about 15 minutes)

Goal: show that every layer is real, connected and explainable, that missing or contradictory
evidence is handled safely, and that the system is advisory only. Each step names the presenter
role. Assign one team member per layer, so that every member speaks about their own part.

## Before the demo (5 minutes beforehand)

```powershell
.\.venv\Scripts\python.exe scripts\check_env.py          # all 12 checks OK
.\.venv\Scripts\python.exe scripts\run_scenarios.py      # 10/10 PASS, regenerates runs/
cd dashboard; npm run build; cd ..
.\.venv\Scripts\python.exe -m uvicorn robomind.api.app:app --port 8000
```

Open <http://127.0.0.1:8000>. Also open Protégé with `ontology/robomind.owl` and run HermiT once, so
that the classifier is warm. Keep `results/evaluation/evaluation_report.md` open in a tab.

## 1. Framing (1 min) — team lead

- Point at the **ADVISORY ONLY** banner. RoboMind recommends; the supervisor decides; it is
  simulation only, with no hardware interface. A real deployment would need an emergency stop,
  certified safety hardware and a formal safety assessment.
- Show the architecture diagram (`docs/diagrams/architecture.png`): six required layers plus the
  extension, all feeding one decision.
- Read the header numbers, which come from the backend: 86 OWL classes, 20 inferred classifications,
  9 SPARQL competency questions, 60 Prolog rules, 11 BN nodes, 14 fuzzy rules, HMM extension.

## 2. Ontology in Protégé (2 min) — ontology owner

- Show the asserted class tree, then switch to *Inferred* after running HermiT. `LidarFault` and
  `CameraFault` appear under **SafetyCriticalFault**.
- Select individual `A2` and show the inferred type **NarrowAisle**. Click "?" to show the
  explanation: `hasWidth 1.2` + `NarrowAisle ≡ Aisle ⊓ ∃hasWidth.float[< 1.5]`.
- Optional: add `test_bot : Robot, Human` and show the inconsistency. Undo without saving.

## 3. Nominal run, S01 (1 min) — integration owner

- Select **S01**, then press **Run to end**. Every tick is PROCEED at 1.43 m/s.
- In the **Rules & proof** tab, r47 ← r21 (default: no exception applies). Point out that the default
  conclusion holds only because no exception is provable (negation as failure).

## 4. Defaults and exceptions, S03 wet floor (1.5 min) — rules owner

- Run **S03**. The robot slows to 0.8 m/s.
- **Why not nominal?** r23 (wet-floor exception) ← r16 (KG hazard report). Show the proof tree.
- In the **Ontology** tab, C_MAIN is a HazardousZone (HermiT-inferred) with mitigation `act_slow_down` from the KG.
- In the **Fuzzy** tab, the fuzzy controller proposes a speed, and the arbiter applies min(fuzzy, rule ceiling).
  Move the what-if sliders to show the graded response, compared with a crisp threshold.

## 5. Contradictory sensors, S08 (2.5 min) — Bayesian network owner + extension owner

- Run **S08**, step by step (Step ▸). The camera sees a worker; the LiDAR (people-blind fault) does not.
- The decision panel lists the conflicts: **bn_vs_camera_rule** (the BN rates the camera a likely
  false positive, P = 0.02), **camera_vs_lidar** and **ontology_vs_observation** (a person in a
  VehicleOnlyZone). Each one shows its resolution: the dangerous hypothesis is kept, and supervisor
  confirmation is requested.
- At **tick 5** the camera misses the worker, and the BN drops to P = 0.0001. Two mechanisms
  independently keep the robot at reduced speed:
  - **r56 (persistence):** the worker was seen 2.1 m ahead a moment ago. This is the proof shown
    in the Rules tab.
  - **r59 (HMM):** open the **HMM** tab. The single-tick posterior is 0.02, but the filter keeps
    0.22 ≥ 0.2.

  The remembered distance also feeds the fuzzy controller, so the advised speed drops to 0.64 m/s.
  The ablation shows a near miss only when *both* mechanisms are removed.
- At tick 6 the worker is within 2 m, so the robot STOPs (r41 ← r32 ← r11 ← r3).
- In the **Bayesian net** tab, the what-if panel shows explaining away. Set CameraPerson=yes,
  LidarObstacle=no, and P(LidarFault) rises.

## 6. Missing evidence, S06 LiDAR dropout (1 min) — rules owner

- Run **S06**. From tick 2 the LiDAR status is *missing*. The robot creeps at 0.3 m/s, and the panel
  says **Information needed: lidar**.
- The key sentence: "No obstacle detected" is not "no obstacle present". Rule r6 only concludes the path
  is clear if both detectors work (guarded negation as failure). See `docs/cwa_vs_owa.md`.
- Live what-if: in S01, tick the **camera** dropout box and press Step. The decision changes
  immediately, with info needed.

## 7. Planning and resources, S05 / S09 (1.5 min) — planning owner

- **S05** (battery 19 %): the plan contains `charge`; the ontology re-classifies amr1 as
  LowBatteryRobot; the action is RECHARGE. Show the **Plan** tab.
- **S09** (12 %, charger out of service): the planner proves the problem unsolvable, so the plan
  status is *impossible* and the action is ABANDON with a request for supervisor assistance (r40).
- Mention `results/planning/planning_report.md`: removing the charger turns an 11-step plan into an
  unsolvable problem.

## 8. Supervisor override and veto, S10 (1 min) — integration owner

- Select **S10** (85 kg box, worker in the 1.2 m aisle A2). Set the override to **proceed** and press Step.
- Result: WAIT, with "Supervisor override proceed: REJECTED by a hard safety rule" (r58: the robot must
  yield in an occupied narrow aisle). The override is non-monotonic revision with safety vetoes.

## 9. Knowledge graph and evaluation (1.5 min) — KG owner + evaluation owner

- In the **Knowledge graph** tab, run CQ1 (hazardous zones and their mitigations) and CQ9 (the decision
  log written by the pipeline).
- In the **Evaluation** tab, 10/10 scenarios meet the expert labels. Then show
  `results/evaluation/evaluation_report.md`:
  - robustness over 5 more seeds: 49 / 50 runs pass, with 0 unsafe ticks. Explain the one failure
    (S08, seed 5): the camera missed the worker on the labelled tick, so the arbiter, which checks
    each tick on its own, flagged no conflict. The robot was still slowed by r56;
  - the ablation, where removing the ontology classes or the plan status breaks scenarios, and
    removing the HMM and short-term memory together causes a near miss;
  - the probe of an unreported wet floor;
  - the explanation rubric.
- Be honest about the BN finding: in the labelled scenarios it corroborates direct evidence rather
  than deciding alone.

## Likely questions — have these files ready

| Question | Show |
|---|---|
| "Where is the inferred classification?" | Protégé Inferred view; `ontology/reasoner_output/reasoner_report.md` |
| "Show a backtracking trace." | `docs/evidence/prolog_trace.txt` |
| "Where do the probabilities come from?" | `docs/assumptions.md` EA-1..EA-13; `robomind/diagnosis/bn_model.py` CPT_SOURCES |
| "What if the plan becomes impossible?" | S09; `planning/problems/p04*.pddl` |
| "Is the data real?" | No. It is SYNTHETIC: simulator logs, labelled as synthetic in file names and headers |
| "Could this drive a real robot?" | No. Advisory only; see the safety section in the report |
