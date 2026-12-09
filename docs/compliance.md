# Assignment compliance matrix

Every requirement extracted from the assignment PDF, with where it is met and how to check it.
Status: ✅ met · ⚠️ met with a caveat or team action needed.

## A. Required layers

| # | Requirement (minimum) | Delivered | Evidence | Status |
|---|---|---|---|---|
| A1 | OWL ontology in Protégé + HermiT/Pellet; ≥25 classes; ≥3 inferred classifications not asserted | 100 classes, 23 object + 15 data properties, 12 defined classes; HermiT: 23 inferred individual types + 3 inferred subsumptions (incl. NoGoZone ⊑ HazardousZone); consistent | `ontology/robomind.owl`, `ontology/reasoner_output/reasoner_report.md`, `docs/protege_guide.md` | ⚠️ Protégé screenshots must be taken by the team (GUI) |
| A2 | Knowledge graph, SPARQL, ≥6 competency queries with results | 9 CQs, all return results; KG updated every tick (observations, mission log, decisions) | `knowledge_graph/queries/`, `knowledge_graph/results/results.md` | ✅ |
| A3 | SWI-Prolog, ≥30 rules, why/how explanation | 62 rules (r1–r62), defaults + exceptions, guarded NAF, `prove/2` meta-interpreter with why / how / why-not; plunit 32 tests | `rules/robomind.pl`, `rules/explain.pl`, `rules/tests.pl`, `docs/evidence/` | ✅ |
| A4 | pgmpy BN ≥8 nodes; exact + sampling inference; error comparison | 11 nodes; variable elimination; likelihood weighting + rejection sampling; error vs N; MLE / BDeu learning | `robomind/diagnosis/`, `results/bn/`, `notebooks/02_bayesian_network.ipynb` | ✅ |
| A5 | scikit-fuzzy, ≥3 inputs, 1 output, ≥12 rules | 3 inputs, 1 output, 14 Mamdani rules, centroid | `robomind/control/fuzzy_speed.py`, `results/fuzzy/` | ✅ |
| A6 | PDDL domain, problems, generated plan | domain `domestic-service-robot` + 9 problems + plans, validated; impossible case; charge-first mode | `planning/`, `results/planning/planning_report.md` | ✅ |
| A7 | Runnable integrated program, README, 10 scenarios | `scripts/run_scenarios.py` runs all 10 through every layer; FastAPI + React dashboard | `README.md`, `results/scenarios/`, `results/evaluation/` | ✅ |

## B. Scope

| # | Requirement | Where |
|---|---|---|
| B1 | Knowledge allocation and why no single formalism suffices | `docs/knowledge_allocation.md`; report Q1 |
| B2 | Ontology covers robots, sensors, actuators, capabilities, zones, objects, tasks, hazards, faults, recovery; consistency, classification, inferred relations | `docs/diagrams/ontology.png`; reasoner report (inferred triples and subsumptions) |
| B3 | Facts, rules, unification, backtracking, NAF, defaults with exceptions | `docs/evidence/prolog_trace.txt`; report Q4 and Q5 |
| B4 | Variable elimination, sampling, parameter estimation | `results/bn/bn_report.md` |
| B5 | Fuzzy controls a continuous output; compared with a crisp rule | `results/fuzzy/fuzzy_report.md` |
| B6 | move, pick, place, charge, wait, hand-over under resource limits (battery levels, one dock, one manipulator slot) | `planning/domain.pddl` |
| B7 | Reproducible, tested on realistic scenarios | `config/settings.yaml` seed 42; 10 scenarios + 5 seeds; pytest + plunit |

## C. Rules and constraints

| # | Requirement | Where | Status |
|---|---|---|---|
| C1 | Ontology consistent; report shows reasoner output | reasoner report + inconsistency demo; Protégé screenshots (team) | ⚠️ screenshots |
| C2 | Missing reading → safe fallback or states what information is needed | S06; rules r2, r6, r8, r30, r50; BN sums out missing; fuzzy substitution; one-tick tag miss bridged by r62 (S07) | ✅ |
| C3 | Defaults with exceptions (nominal speed overridden by person, wet floor, narrow passage) | r21 default; r22–r28 and r60 exceptions; plunit `exception_retracts_conclusion_nonmonotonic` | ✅ |
| C4 | CWA vs OWA discussion incl. "no obstacle detected ≠ no obstacle present" | `docs/cwa_vs_owa.md`; report | ✅ |
| C5 | BN structure justified; every probability cited, from data, or a stated expert assumption | `docs/assumptions.md` EA-1..EA-13; `CPT_SOURCES` in code | ✅ |
| C6 | Membership functions justified; fuzzy vs crisp on ≥5 inputs | `docs/fuzzy_design.md`; 12 comparison inputs | ✅ |
| C7 | Plan valid under limited resources; show impossible case | one charging dock, battery levels, one manipulator slot; p04 / p05 and S09 | ✅ |
| C8 | Every explanation names rule / axiom / probability / fuzzy rule | `explanation.py`; rubric in `results/evaluation/evaluation_report.md` | ✅ |
| C9 | ≥3 credible cited sources; synthetic data labelled | `docs/sources.md` (3 standards, 8 textbooks, 5 papers); `SYNTHETIC` in data file names and headers | ⚠️ team must check the ISO 13482 / ISO 12100 texts |
| C10 | Imported ontologies attributed; no Wumpus / family / medical examples | own modelling; IEEE 1872 / KnowRob cited as inspiration only | ✅ |
| C11 | Git repo, README, installation, fixed seeds, per-member commit history | README, seeds, phase-by-phase commit history | ⚠️ each member should also commit their own work |
| C12 | Limits, risk of wrong decisions; emergency stop, certified hardware, formal safety assessment | report section "Safety, ethics and limitations"; dashboard banner | ✅ |
| C13 | AI for assistance only; every member can explain every part | `docs/viva_notes.md` | ⚠️ team preparation |

## D. Robot and extension

| # | Requirement | Status |
|---|---|---|
| D1 | Register robot type on the LMS (domestic service robot) | ⚠️ team action |
| D2 | One extension chosen by the leader's roll-number digit | ✅ Markov decision process implemented (`robomind/extension/mdp.py`, `results/mdp/`, report §15); B2 resolved |

## E. Report questions (≥10 required; all 16 answered)

See `docs/report/RoboMind_report.md`. Each answer cites a file generated by running the code.

## Deliverables

| Deliverable | Location |
|---|---|
| Runnable project + README | repository root |
| Integrated pipeline | `robomind/integration/pipeline.py` |
| Functional dashboard | `dashboard/` + `robomind/api/app.py` |
| 10 scenarios + results | `scenarios/`, `results/scenarios/` |
| Tests + evaluation | `tests/`, `rules/tests.pl`, `results/evaluation/` |
| Ontology + reasoner evidence | `ontology/`, `docs/protege_guide.md` |
| PDDL files | `planning/` |
| Report with diagrams | `docs/report/`, `docs/diagrams/` |
| Demo walkthrough | `docs/demo_walkthrough.md` |
| Viva notes | `docs/viva_notes.md` |
