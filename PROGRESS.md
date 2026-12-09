# RoboMind — Progress Log

## Phase 0 — Environment setup ✅

- Python 3.11 virtual environment (`.venv`) — Python 3.14 was avoided for library compatibility.
- Installed: owlready2 0.51, rdflib 7.6, pgmpy 1.1.2, scikit-fuzzy 0.5, pyperplan, FastAPI, pytest.
- SWI-Prolog 11.0.2 installed silently into `tools/swipl` (git-ignored).
- Protégé 5.6.9 extracted into `tools/Protege-5.6.9`; its bundled Temurin JRE 11 runs HermiT from Python.
- `janus-swi` (Python↔Prolog bridge) could not be built on Windows without a C compiler,
  so Prolog is driven as a persistent `swipl` subprocess speaking JSON (no extra dependency).
- Tested: `python scripts/check_env.py` → all 12 checks pass; HermiT smoke test inferred a
  defined class membership; pyperplan and swipl execute.

**Open item:** the machine's global Git identity is not the user's — commits are on hold until
the author identity is confirmed (see final notes).

## Phase 1 — Domain knowledge, sources, scenarios ✅

- `docs/sources.md` — 3 standards (ISO 3691-4, ANSI/RIA R15.08-1, IEEE 1872), 7 textbooks,
  4 papers, software citations. No numeric value is attributed to a standard (honesty note).
- `docs/knowledge_allocation.md` — which knowledge goes in which formalism and why (report Q1).
- `docs/assumptions.md` — stated expert assumptions A1–A9 + stopping-distance derivation.
- `docs/scenario_guidelines.md` — labelling guidelines G1–G10 used for expert labels.
- `config/warehouse.yaml` — 26×13 m warehouse, 11 zones, items, charger, hand-over worker.
- `scenarios/s01..s10.yaml` — 10 scenarios with expected decisions written from the guidelines.
- Open: labels are drafted, **to be reviewed by a team member acting as domain expert**.

## Phase 2 — Warehouse simulator ✅

- `robomind/sim/world.py` — grid, zones, zone adjacency graph, BFS paths (zone-restricted,
  blocked-cell aware).
- `robomind/sim/scenario.py` — scenario loader + validator (rejects bad cells, zones, actions).
- `robomind/sim/simulator.py` — robot motion along a plan, pick/place/hand-over/charge,
  battery drain, scripted people and forklifts, SYNTHETIC sensor models: LiDAR (noise, misses,
  ghosts, dropout, misses-persons fault), camera person detector (TPR/FPR), forklift UWB
  beacon with intended route, battery monitor, wheel-slip odometry. Missing readings are `None`
  with status `missing`, never silently "clear".
- Tested: `pytest tests/test_sim.py` → 10 passed (determinism with fixed seed, dropout ≠ clear,
  blocked-cell detour, pick/hand-over payload, charger outage).

## Phase 3 — Ontology and knowledge graph ✅

- `ontology/build_ontology.py` → `ontology/robomind.owl` (RDF/XML, opens in Protégé):
  86 classes, 22 object properties, 15 data properties, 38 individuals; disjointness axioms,
  existential/value/data-range restrictions, property chains (hasSensor∘providesCapability ⊑
  hasCapability), symmetric/transitive/inverse properties, 11 defined classes.
- `robomind/ontology/reasoner.py` — HermiT via owlready2 (Protégé's JRE), situation ABox per
  scenario, asserted-vs-inferred diff, disk cache, inconsistency check.
- `scripts/run_reasoner.py` → `ontology/reasoner_output/` (real HermiT output): consistent,
  20 inferred individual classifications, 2 inferred subsumptions (LidarFault, CameraFault ⊑
  SafetyCriticalFault), 13 inferred property assertions, inconsistency demo rejected.
- `robomind/kg/graph.py` — rdflib KG over the *inferred* ontology + observations, missions,
  mission-log events, decisions; runtime SPARQL used by the pipeline (zone context, adjacency,
  blocked zones, operational charger, recovery actions).
- `knowledge_graph/queries/cq01..cq09.rq`, `scripts/build_kg.py`, `scripts/run_competency_queries.py`
  → `knowledge_graph/results/results.md` + CSVs. 8 of 9 CQs answered now; CQ9 (decision log)
  is filled once the pipeline exists (Phase 8).
- Tested: `pytest` → 24 passed (14 new: ≥25 classes, consistency, 6 inferred-not-asserted
  classifications, TBox subsumption, a non-entailment, inconsistency detection, KG queries).
- Manual step for the team: open `ontology/robomind.owl` in Protégé (tools/Protege-5.6.9/Protege.exe),
  run Reasoner → HermiT, and screenshot the inferred hierarchy for the report.

## Phase 4 — Prolog rule base ✅

- `rules/robomind.pl` — 54 rule clauses (r1–r54), each with `rule_text/2` wording; facts,
  unification, backtracking, negation as failure guarded by sensor health (CWA-safe),
  default nominal speed with 7 exceptions (r21–r28), speed modes, forklift right-of-way,
  narrow-aisle occupancy, battery, plan status, supervisor override with safety veto,
  information-needed and conflict rules.
- `rules/explain.pl` — meta-interpreter `prove/2` (proof trees), `how/1`, `why/1`, `why_not/1`,
  Byrd-box tracing (call/exit/redo/fail), `decide/2` (all candidate actions by backtracking,
  highest priority wins; most restrictive speed mode wins).
- `rules/server.pl` + `robomind/rules/prolog_bridge.py` — persistent swipl process, JSON lines;
  facts sent as data (unknown predicates rejected).
- `rules/demo_trace.pl` → `docs/evidence/prolog_trace.txt` (search/backtracking trace, Q4);
  `docs/evidence/prolog_why_how_wet_floor.txt` (rule with exception, Q5).
- `docs/cwa_vs_owa.md` — closed vs open world, "no obstacle detected ≠ no obstacle present".
- Tested: plunit 21/21 pass (`swipl -g run_tests -t halt rules/tests.pl`); pytest
  `tests/test_rules.py` 6/6 pass.

## Phase 5 — Bayesian network ✅

- `robomind/diagnosis/bn_model.py` — 11 nodes / 12 edges, structure justified causally, every CPT
  a documented expert assumption (EA-1..EA-11); evidence mapping that sums out missing sensors;
  exact inference (variable elimination); likelihood weighting + rejection sampling; d-separation.
- `robomind/diagnosis/data.py` — SYNTHETIC training logs produced by the real simulator in
  randomised situations (site statistics differ from expert CPTs).
- `robomind/diagnosis/learning.py` — MLE and Bayesian (BDeu) parameter estimation, CPT distance.
- `scripts/bn_experiments.py` → `results/bn/` (structure figure, d-separation table, exact vs
  sampling error vs N, learning error vs data size, selected parameters, summary.json).
  Findings: sampling error ∝ 1/√N; rejection sampling ~70× slower than likelihood weighting at
  N=30 000; with ≤100 rows MLE gives ~30 zero/one entries and unstable posteriors (0.50 ± 0.50),
  BDeu stays stable; learned "faulty LiDAR sees person" = 0.019 vs expert 0.20.
- Tested: `tests/test_bn.py` 9 passed (explaining away, missing evidence ≠ "no", sampling ≈ exact,
  learning recovers the generator's LiDAR-fault rate 0.05).

## Phase 6 — Fuzzy control ✅

- `robomind/control/fuzzy_speed.py` — 3 inputs (distance, P(FloorWet) from the BN, payload),
  1 output (safe speed), 14 Mamdani rules, centroid; fired-rule strengths for explanations;
  conservative substitution for missing inputs; crisp threshold baseline.
- `scripts/fuzzy_experiments.py` → `results/fuzzy/` (membership plots, fuzzy-vs-crisp sweep,
  control surface, 12-input comparison table with stopping distances).
- `docs/fuzzy_design.md` — membership-function justification and limitations.
- Tested: `tests/test_fuzzy.py` 7 passed. The monotonicity test exposed an asymmetric output
  set causing speed to dip with distance; fixed by symmetric interior sets.

## Phase 7 — PDDL planning ✅

- `planning/domain.pddl` — STRIPS + typing: move, wait, pick, place, hand-over, charge. Resources:
  discrete battery levels (5 % per zone move above the 10 % reserve), one cargo slot, one charger
  (`charger-ok`), forklift right-of-way (`junction-busy` → wait), blocked zones (no `clear`).
- `robomind/planning/planner.py` — problem generation from KG state, pyperplan A* + LM-cut,
  status classification (ok / rerouted / needs_charge / impossible / done) with reasons,
  independent plan validator (replays the plan on the grounded STRIPS task), plan → simulator steps.
- `scripts/planning_experiments.py` → `planning/problems/p01..p08.pddl`, `planning/plans/*.plan`,
  `results/planning/planning_report.md`. Removing the charger (p03 → p04) turns a valid 11-step
  plan into a proven-unsolvable problem; one gripper forces two round trips (p07).
- Tested: `tests/test_planning.py` 10 passed (≈95 s; optimal search on the two-item mission).

## Phase 8 — Integration and decision arbiter ✅

- `robomind/integration/pipeline.py` — one tick = simulator observation → KG update + ontology
  zone context (HermiT re-run when the battery crosses 20 % or the fault set changes) → BN
  posteriors (missing sensors summed out) → fuzzy speed → PDDL (re-plan when the planning state
  signature changes) → Prolog policy with proof trees → arbiter → explanation → KG decision log.
  Short-term person memory feeds persistence rule r56.
- `robomind/integration/arbiter.py` — safety-dominance resolution; 8 conflict types detected and
  recorded with the applied resolution (fuzzy vs rules, BN vs camera rule, camera vs LiDAR,
  KG vs BN floor, ontology vs observation, plan vs rules, vetoed override, fuzzy vs zero-speed action).
- `robomind/integration/explanation.py` — every decision names its Prolog rules (with wording),
  ontology axioms (marked HermiT-inferred or asserted), BN posteriors and thresholds, fired fuzzy
  rules, plan status, missing information and resolved conflicts.
- `robomind/integration/checks.py` — expert-label checks and a ground-truth safety check
  (moving while a real person on the path is closer than the stopping distance v·t_r + v²/2a).
- `scripts/run_scenarios.py` → `runs/<ID>.json`, `results/scenarios/scenario_results.md`, `summary.json`.
- Results: **10/10 scenarios meet every labelled criterion; 0 unsafe ticks** (ground truth).
- Findings fixed during integration:
  - S08 (camera miss + LiDAR blind to people): the memoryless pipeline returned to 1.43 m/s with a
    person 1.76 m ahead → added r56 (a person seen ≤ 3 ticks ago is still assumed present).
  - A supervisor "proceed" override was accepted in S10 while a person blocked the 1.2 m aisle →
    r49 only covered person-in-stopping-distance; added r57 (no motion override while any rule
    requires stop) and r58 (no motion override while the robot must yield).
- KG rebuilt from pipeline runs: all 9 competency queries answer (CQ9 decision log: 7 rows).
- Tested: `tests/test_pipeline.py` 31 tests (labels, safety, determinism, every layer present,
  explanation content, speed ≤ ceiling and ≤ fuzzy, missing LiDAR, persistence, override veto);
  plunit 23/23 (no choicepoint warnings).

## Phase 8b — Extension: hidden Markov model ✅ (mapping unconfirmed — blocker B2)

- The roll-number → extension mapping is not in the PDF. HMM chosen and made configurable
  (`extension.selected` in settings.yaml), because S08 showed the need for temporal filtering.
  docs/extension.md records the blocker and what the core system already provides for the other four options.
- `robomind/extension/hmm.py` — 2-state person-presence HMM over (camera, LiDAR) symbols, missing =
  uninformative; forward filter, forward–backward smoother, Viterbi; supervised MLE and Baum–Welch.
- `robomind/extension/hmm_data.py` — SYNTHETIC labelled episodes from the simulator.
- Integrated: `prob(person_track, P)` → rule **r59** → person_possible → reduced speed; shown in explanations.
- `scripts/hmm_experiments.py` → `results/hmm/` (comparison.csv, parameters.json, example_episode.png,
  s08_trace.csv, hmm_report.md). The filter raises the flag rate on present-but-camera-silent ticks
  from 0.80 to 0.89, at the cost of onset lag (covered by the camera rule) and more false flags
  (0.018 → 0.031). In S08 tick 5 the HMM keeps P = 0.22 while the BN gives 0.0001.
- Tested: `tests/test_hmm.py` 8 passed (filter / smoother / Viterbi equal brute-force enumeration,
  missing ≠ absence, learning recovers simulator rates, EM monotone); plunit 25/25; scenarios still
  10/10 with 0 unsafe ticks.
- Rule base: 59 rules (r1–r59).

## Phase 9 — FastAPI backend + React dashboard ✅

- `robomind/api/app.py` — FastAPI: world, scenarios, rules, overview (headline numbers read from the
  generated artefacts), live sessions (`POST /api/sessions`, `/step` with supervisor override and
  sensor-dropout injection), stored runs, BN what-if (`/api/bn/query`), fuzzy what-if, stored SPARQL
  competency questions (no arbitrary SPARQL from the browser), result figures. One global lock
  serialises ticks (shared Prolog engine). It serves the built dashboard at `/`.
- `dashboard/` — React 19 + Vite 8 + TypeScript, no UI library. Advisory banner; annotated warehouse
  map (robot coloured by advised action, route, people, forklifts, wet and blocked cells, charger,
  items); decision card (action, advised speed vs rule ceiling vs fuzzy, explanation, override
  verdict, info needed, conflicts + resolutions); tick timeline; expert label + live check + ground
  truth safety check; tabs for rules (collapsible proof trees, all candidates / modes, why-not-nominal),
  ontology (HermiT-inferred classes marked), Bayesian network (+ what-if evidence), HMM (belief plot),
  fuzzy (+ what-if sliders), plan, knowledge graph (SPARQL runner), evaluation.
- Tested: `tests/test_api.py` 6 passed (real pipeline behind the API, override veto, fault injection,
  what-if tools, input validation incl. path traversal); `npm run build` (tsc strict) clean; browser
  check with Playwright on S08 and S10 → screenshots in `docs/screenshots/`.
- Found in the browser: a vetoed override was listed once per alternative proof → `decide/2` now
  keeps one proof per rejected override (test added).

## Phase 10 — Testing and evaluation ✅

- `scripts/evaluate.py` → `results/evaluation/`. It writes `evaluation_report.md`, `ablation.csv` / `.png`,
  `robustness.csv`, `probe_unreported_wet_floor.csv`, `explanation_rubric.csv` and `summary.json`. Safety is
  judged on simulator ground truth: a tick is *unsafe* if the robot moves with a person inside its
  stopping distance, and a *near miss* if the person is inside that distance + 0.5 m.
- **Seed 42:** 10/10 scenarios, 23/23 criteria, 0 unsafe ticks, 0 near misses.
- **Robustness, seeds 1–5:** 49/50 runs pass, 0 unsafe ticks, 0 near misses.
  - The failure is S08 with seed 5. The camera misses the worker on the labelled tick 2, so the
    arbiter, which checks each tick on its own, flags no conflict at that tick.
  - The action and speed are still correct: slow at 0.8 m/s through r56.
  - This is reported as a limitation, not tuned away.
- **Ablation** (one layer off at a time):
  - − ontology classes fails S07 and S10;
  - − planner status fails S04 and S09;
  - − fuzzy changes 31 ticks (no graded speed);
  - − HMM and memory together gives a near miss at S08 tick 5;
  - − BN changes no labelled decision (an honest negative result: the BN corroborates and explains;
    `collision_risk_high` is unused).
- **Probe** (S03 with an unreported wet floor): max P(FloorWet) is 0.16, because a missing report
  is evidence against a wet floor (EA-9). This led to **r60**: repeated wheel slip, 2 of the last 3
  ticks, is an exception to nominal speed. r60 slows the robot on 3 of the 5 wet ticks; without it,
  none are slowed.
- **Explanation rubric:** E1–E10 hold on 76/76 decisions.
- **Fix found by the evaluation:** at S08 tick 5 the remembered person distance (r56) now also
  feeds the fuzzy controller, so the speed is 0.64 m/s instead of 0.8.
- **Tested:**
  - plunit 27/27, adding the r60 tests and the non-monotonic exception test;
  - pytest: 101 passed (full suite, 4 min 24 s);
  - HMM experiments, KG and the 9 CQs regenerated (CQ9 decision counts sum to the 76 decisions).
- **Rule base:** 60 rules (r1–r60).

## Phase 11 — Report, diagrams, documentation, demo ✅

- `docs/report/RoboMind_report.md`: the final report. It answers all 16 assignment questions with
  evidence generated by the code, includes the evaluation (§14), the extension (§15), safety and
  ethics (§16), and appendices on reproduction, CWA vs OWA, limitations and references.
- `scripts/make_diagrams.py`: architecture, ontology and arbiter diagrams in `docs/diagrams/`
  (.drawio, .png and .svg).
- `scripts/build_notebooks.py`: six executed notebooks, covering ontology/KG/rules, BN, fuzzy,
  planning, HMM and evaluation.
- README rewritten: results at a glance, installation, running and testing.
- New or updated documents:
  - `docs/compliance.md` (requirement matrix);
  - `docs/demo_walkthrough.md`;
  - `docs/viva_notes.md`;
  - `docs/protege_guide.md`;
  - `docs/sources.md` (Rabiner added as P5);
  - `docs/extension.md`.
- Corrections made while writing:
  - S06 fuzzy proposal: 0.58, not 1.4;
  - S08 tick 5 proof: r56, with r59 also applying;
  - MLE and Baum–Welch agree within about 0.02, not 0.01;
  - a notebook bug (`fired` holds tuples).
- Final check: pytest 101 passed, plunit 27/27, all 6 notebooks execute without errors, `npm run build` clean.

## Open items / blockers

- **B1 Git identity:** the global git user is "Maryam Fatima", so no commits have been made. Confirm the author name and email to use.
- **B2 Extension mapping:** confirm the roll-number digit → extension (HMM implemented by default).
- **B3 Expert review:** scenario labels and CPT / fuzzy / HMM assumptions were drafted from the
  guidelines and must be reviewed by the team's domain expert. The ISO 3691-4 and ANSI/RIA R15.08
  texts must be checked by the team (no numbers in this project are attributed to them).
