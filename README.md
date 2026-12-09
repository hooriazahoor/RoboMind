# RoboMind — Hybrid Knowledge-Based Decision Support for a Domestic Service Robot

> **ADVISORY ONLY — SIMULATION ONLY.** RoboMind recommends actions to a human supervisor
> for a *simulated* domestic service robot. It never commands a real robot.
> Any real deployment would also need a hardware emergency stop, certified safety
> sensors and controllers, and a formal safety assessment (for example against ISO 13482).

This is a Problem-Based Learning project: *A Hybrid Knowledge-Based Decision-Making System for Safe
Autonomous Robot Operation*. The robot type is a **domestic service robot** that fetches and
carries household items (a tea mug, a medicine box, a laundry basket) for the residents of a
single-storey home. The system covers collision avoidance with residents, a toddler and a pet,
the pet's right-of-way at hallway junctions, narrow doorways, wet floors, a stair landing that is
never entered, sensor faults, and battery-aware fetch-and-carry missions.

Every 0.5 s simulator tick passes through six reasoning layers and one extension. All of them
contribute to a single advised action and speed, and the system explains each decision.

![Architecture](docs/diagrams/architecture.png)

| Layer | Technology | Size | Main code |
|---|---|---|---|
| Ontology | OWL 2 DL, Protégé, HermiT (owlready2) | 100 classes, 38 properties, 12 defined classes, 23 inferred classifications | `ontology/build_ontology.py`, `robomind/ontology/reasoner.py` |
| Knowledge graph | RDF + SPARQL (rdflib) | 9 competency questions; observations, mission log and decisions | `robomind/kg/graph.py`, `knowledge_graph/queries/` |
| Rules | SWI-Prolog 11 | 62 rules, defaults with exceptions, why / how / why-not | `rules/robomind.pl`, `rules/explain.pl` |
| Bayesian network | pgmpy | 11 nodes; exact and sampling inference; MLE and BDeu learning | `robomind/diagnosis/` |
| Fuzzy control | scikit-fuzzy | 3 inputs, 1 output, 14 Mamdani rules | `robomind/control/fuzzy_speed.py` |
| Planning | PDDL (STRIPS) + pyperplan | 6 action types; battery, charging dock and manipulator limits; no-go zones | `planning/`, `robomind/planning/planner.py` |
| Extension | Markov decision process | Value iteration over (zone, battery, mission stage): P(complete without charging), charge-first advice | `robomind/extension/mdp.py` |
| Integration | Python | Arbiter with safety dominance, 9 conflict types, explanation builder | `robomind/integration/` |
| Interface | FastAPI + React 19 / Vite / TypeScript | Live dashboard showing real backend outputs | `robomind/api/app.py`, `dashboard/` |

## Results at a glance

All numbers below come from scripts in this repository. All data is **SYNTHETIC**.

| Check | Result | Source |
|---|---|---|
| 10 scenarios against expert labels | **10 / 10 pass**, 23 / 23 criteria | `results/scenarios/scenario_results.md` |
| Ground-truth safety (moving while a real person is inside the stopping distance) | **0 unsafe ticks**, 0 near misses | `results/evaluation/evaluation_report.md` |
| Robustness, 5 more simulator seeds | **49 / 50** runs pass, 0 unsafe ticks (S08 at seed 5 fails "conflict flagged": the camera missed the toddler for one tick) | `results/evaluation/robustness.csv` |
| Ablation, each layer switched off | Every layer is needed for at least one scenario: − ontology 8 / 10, − BN 9, − MDP 9, − fuzzy 9, − planner 8, − memory 9 | `results/evaluation/ablation.csv` |
| Explanation rubric (automated, 11 criteria) | 76 / 76 decisions meet all 11 | `results/evaluation/explanation_rubric.csv` |
| Latency | 689 ms a tick on average, p95 896 ms (not real-time) | `results/evaluation/summary.json` |
| MDP extension | At 32 % battery the PDDL plan is valid but completes only 26 % of the time under the detour model; the MDP advises charging first, and the robot recharges (report §15) | `results/mdp/mdp_report.md` |
| Python tests | pytest, 120 passed | `tests/` |
| Prolog tests | plunit, 32 / 32 | `rules/tests.pl` |

The final report answers all 16 assignment questions with this evidence:
**[docs/report/RoboMind_report.md](docs/report/RoboMind_report.md)**.

## Installation (Windows; tested on Windows 11)

You need Python 3.11, Git, and Node.js 18 or later (Node is only needed for the dashboard).

```powershell
# 1. Python environment
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. SWI-Prolog 11 (rule base): silent install into tools/swipl
#    Download swipl-11.0.2-1.x64.exe from https://www.swi-prolog.org/download/stable
.\swipl-11.0.2-1.x64.exe /S /D=$PWD\tools\swipl

# 3. Protégé 5.6.9 (ontology editor). Its bundled Java also runs HermiT from Python.
#    Download Protege-5.6.9-win.zip from https://github.com/protegeproject/protege-distribution/releases
Expand-Archive Protege-5.6.9-win.zip -DestinationPath tools\

# 4. Dashboard dependencies
cd dashboard; npm install; npm run build; cd ..

# 5. Verify everything
.\.venv\Scripts\python.exe scripts\check_env.py
```

Python finds tools installed elsewhere through the `PATH`. You can also point to them with the
environment variables `ROBOMIND_SWIPL` (the path to `swipl`) and `ROBOMIND_JAVA` (the path to `java`).

On Linux or macOS the same steps apply. Use `python3 -m venv`, install `swi-prolog` with your
package manager, and use any Java 11 or later runtime. Replace `.\.venv\Scripts\python.exe` with
`.venv/bin/python`.

## Running

In the commands below, `py` means `.\.venv\Scripts\python.exe`.

### Integrated system: the 10 scenarios

```powershell
py scripts\run_scenarios.py               # all 10 → runs\S01.json … and results\scenarios\
py scripts\run_scenarios.py S08 S10       # selected scenarios
py scripts\run_scenarios.py S08 --trace-tick 5   # also record the Prolog search trace at tick 5
```

### Dashboard (FastAPI + React)

```powershell
cd dashboard; npm run build; cd ..        # once, or after changing the frontend
py -m uvicorn robomind.api.app:app --port 8000
# open http://127.0.0.1:8000
```

For frontend development with hot reload, run `npm run dev` in `dashboard/` and open
<http://localhost:5173>. Vite proxies `/api` to port 8000.

The dashboard can do the following:

- Step or run any scenario on the home map (rooms, the hatched stair no-go zone, residents, the pet).
- Show the decision, its explanation and the Prolog proof tree.
- Show the output of each layer: ontology, Bayesian network (with what-if queries), MDP, fuzzy
  (with what-if sliders), plan, rules, knowledge graph (runs the stored competency questions) and
  evaluation.
- Inject sensor dropouts live, and send supervisor overrides. Unsafe overrides are vetoed by rules.

### Per-layer experiments (each writes a report to `results/`)

```powershell
py scripts\run_reasoner.py               # HermiT: consistency, inferred classes → ontology\reasoner_output\
py scripts\build_kg.py                   # knowledge graph snapshot → knowledge_graph\kg_snapshot.ttl
py scripts\run_competency_queries.py     # 9 SPARQL CQs → knowledge_graph\results\results.md
py scripts\bn_experiments.py             # d-separation, exact vs sampling, learning → results\bn\
py scripts\fuzzy_experiments.py          # fuzzy vs crisp, surfaces → results\fuzzy\
py scripts\planning_experiments.py       # 9 PDDL problems, validated → results\planning\
py scripts\mdp_experiments.py            # MDP extension: battery sweep, sensitivity, Monte Carlo → results\mdp\
py scripts\evaluate.py                   # ablation, robustness, probe, rubric → results\evaluation\  (~20 min)
py scripts\check_g1.py                   # ground-truth G1 check over 6 seeds → results\evaluation\g1_ground_truth.csv
py scripts\make_diagrams.py              # docs\diagrams\*.drawio / .png / .svg
py scripts\build_notebooks.py            # builds and executes notebooks\*.ipynb
swipl -q rules\demo_trace.pl              # backtracking trace (report Q4)
swipl -q rules\demo_why_how.pl            # why / how / why-not for the wet floor (report Q5)
```

To regenerate the ontology file itself, run `py ontology\build_ontology.py`, which writes
`ontology/robomind.owl`. Open that file in Protégé and run HermiT; see
[docs/protege_guide.md](docs/protege_guide.md).

### Testing

```powershell
py -m pytest -q                                   # all Python tests (simulator, ontology/KG, rules, BN, fuzzy, planning, MDP, pipeline, API)
swipl -g run_tests -t halt rules\tests.pl        # 32 Prolog unit tests
cd dashboard; npm run build                       # TypeScript type check + production build
```

## Project structure

```
config/            settings.yaml (seed, thresholds, speeds, MDP), home.yaml (map, rooms, items, residents)
scenarios/         s01 … s10 YAML scenarios with expert-labelled expected behaviour
robomind/
  sim/             seeded 2-D home simulator with noisy and missing sensors
  ontology/        HermiT reasoning and runtime ABox updates
  kg/              RDF knowledge graph, observation and decision logging
  rules/           Python ↔ SWI-Prolog bridge (persistent process, JSON lines)
  diagnosis/       Bayesian network, synthetic data, parameter learning
  control/         fuzzy safe-speed controller
  planning/        PDDL problem generation from the KG, pyperplan, plan validation
  extension/       Markov decision process (battery-aware mission advice)
  integration/     pipeline, arbiter, explanation builder, evaluation checks
  api/             FastAPI backend for the dashboard
ontology/          build_ontology.py, robomind.owl, reasoner_output/
knowledge_graph/   kg_snapshot.ttl, queries/*.rq, results/
rules/             robomind.pl (62 rules), explain.pl (meta-interpreter), server.pl, tests.pl, demo_trace.pl, demo_why_how.pl
planning/          domain.pddl, problems/, plans/
dashboard/         React + TypeScript frontend
scripts/           experiment and generation scripts (see above)
tests/             pytest suites
notebooks/         executed Jupyter notebooks, one per layer plus evaluation
results/           generated reports, CSVs and figures for every layer
runs/              per-scenario JSON traces (every layer, every tick)
data/synthetic/    SYNTHETIC training logs (labelled in file names)
docs/              report, diagrams, assumptions, sources, design notes, demo and viva notes
```

## Documentation

| Document | Content |
|---|---|
| [docs/report/RoboMind_report.md](docs/report/RoboMind_report.md) | Final report: 16 questions, diagrams, evaluation, safety and ethics |
| [docs/compliance.md](docs/compliance.md) | Each assignment requirement, mapped to where it is met |
| [docs/knowledge_allocation.md](docs/knowledge_allocation.md) | Which formalism holds which knowledge, and why |
| [docs/cwa_vs_owa.md](docs/cwa_vs_owa.md) | Closed versus open world; "no obstacle detected ≠ no obstacle present" |
| [docs/assumptions.md](docs/assumptions.md) | Every expert assumption, A1 … A11 and EA-1 … EA-13 |
| [docs/sources.md](docs/sources.md) | Standards, textbooks, papers and software, with their use |
| [docs/fuzzy_design.md](docs/fuzzy_design.md) | Membership-function justification |
| [docs/extension.md](docs/extension.md) | MDP extension: model, integration, results, limitations |
| [docs/protege_guide.md](docs/protege_guide.md) | How to reproduce the reasoner evidence in Protégé |
| [docs/demo_walkthrough.md](docs/demo_walkthrough.md) | 15-minute demo script |
| [docs/viva_notes.md](docs/viva_notes.md) | Per-layer viva preparation |
| [PROGRESS.md](PROGRESS.md) | Phase-by-phase log and open items |

## Reproducibility and data

- All randomness is driven by the single seed in [config/settings.yaml](config/settings.yaml)
  (`seed: 42`). This covers simulator noise, Bayesian sampling, Monte Carlo checks and synthetic data generation.
  Re-running a script gives identical results, and `tests/test_pipeline.py` checks that.
- All sensor data and training logs are **SYNTHETIC** and are labelled as such in file names and
  headers.
- Probabilities and thresholds are **stated expert assumptions** (`docs/assumptions.md`). No
  numeric value is taken from a standard.

## Safety statement

RoboMind is a teaching system for knowledge representation and reasoning. Its software is not
safety-rated. Its probabilities are assumptions, and it has only been evaluated on simulated data.
It must not be connected to real robot hardware. See section 16 of the report.
