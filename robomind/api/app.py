"""FastAPI backend for the RoboMind dashboard.

Every value the dashboard shows comes from these endpoints, which call the real pipeline and the
real reasoning layers (HermiT results, SPARQL, SWI-Prolog, pgmpy, scikit-fuzzy, pyperplan, HMM).

ADVISORY ONLY: this server runs the simulator. It has no interface to robot hardware.

Run:  uvicorn robomind.api.app:app --port 8000
"""

from __future__ import annotations

import csv
import json
import re
import threading
import uuid
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402
from rdflib import Graph  # noqa: E402

from robomind import config  # noqa: E402
from robomind.control.fuzzy_speed import RULE_TEXT as FUZZY_RULE_TEXT  # noqa: E402
from robomind.control.fuzzy_speed import FuzzySpeedController  # noqa: E402
from robomind.diagnosis.bn_model import Diagnoser, cpd_table, network_summary  # noqa: E402
from robomind.integration.checks import evaluate_run, safety_violations  # noqa: E402
from robomind.integration.pipeline import RoboMindPipeline  # noqa: E402
from robomind.kg.graph import _py  # noqa: E402
from robomind.rules.prolog_bridge import count_rules  # noqa: E402
from robomind.sim.scenario import ACTIONS, SensorFault, load_all  # noqa: E402
from robomind.sim.world import Warehouse  # noqa: E402

ADVISORY = ("ADVISORY ONLY - RoboMind recommends, a human supervisor decides. "
            "Simulation only: no connection to any real robot.")

app = FastAPI(title="RoboMind API", version="1.0", description=ADVISORY)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])

_LOCK = threading.Lock()          # the Prolog engine and pgmpy objects are shared: one tick at a time
_SESSIONS: dict[str, dict] = {}
_MAX_SESSIONS = 20
_WORLD = Warehouse()
_DX: Diagnoser | None = None
_FZ: FuzzySpeedController | None = None
_KG: Graph | None = None
FAULTABLE = {"lidar", "camera", "beacon", "battery", "odometry"}


def _scenarios() -> dict:
    return {s.id: s for s in load_all()}


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(line for line in fh if not line.startswith("#")))


# ------------------------------------------------------------------ static knowledge
@app.get("/api/health")
def health():
    return {"ok": True, "advisory": ADVISORY}


@app.get("/api/world")
def world():
    w = _WORLD
    return {
        "width": w.width, "height": w.height, "grid": w.grid,
        "zones": [{"id": z.id, "symbol": z.symbol, "kind": z.kind, "width_m": z.width_m,
                   "allows_pedestrians": z.allows_pedestrians, "anchor": z.anchor} for z in w.zones.values()],
        "charger": w.charger, "items": w.items, "workers": w.workers,
    }


@app.get("/api/scenarios")
def scenarios():
    return [{"id": s.id, "title": s.title, "description": s.description, "ticks": s.ticks,
             "expected": s.expected, "hazards": [h.__dict__ for h in s.hazards],
             "sensor_faults": [f.__dict__ for f in s.sensor_faults], "mission": s.mission}
            for s in _scenarios().values()]


def _rules() -> list[dict]:
    text = (config.RULES_DIR / "robomind.pl").read_text(encoding="utf-8")
    texts = dict(re.findall(r"rule_text\((r\d+),\s*'((?:[^'\\]|\\.|'')*)'\)", text))
    ids = sorted(set(re.findall(r":-\s*rid\((r\d+)\)", text)), key=lambda r: int(r[1:]))
    return [{"id": r, "text": texts.get(r, "").replace("''", "'")} for r in ids]


@app.get("/api/rules")
def rules():
    return {"counts": count_rules(), "rules": _rules()}


@app.get("/api/overview")
def overview():
    """Headline numbers for every layer, read from the artefacts the experiment scripts produce."""
    onto = _read_json(config.ONTOLOGY_DIR / "reasoner_output" / "reasoner_result.json") or {}
    owl_text = (config.ONTOLOGY_DIR / "robomind.owl").read_text(encoding="utf-8")
    cq_dir = config.KG_DIR / "results"
    return {
        "advisory": ADVISORY,
        "extension": config.load_settings().get("extension", {}).get("selected", "none"),
        "ontology": {
            "classes": len(set(re.findall(r'<owl:Class rdf:about="[^"]*#(\w+)"', owl_text))),
            "object_properties": len(re.findall(r"<owl:ObjectProperty ", owl_text)),
            "data_properties": len(re.findall(r"<owl:DatatypeProperty ", owl_text)),
            "reasoner": onto.get("reasoner"), "consistent": onto.get("consistent"),
            "inferred_types": onto.get("inferred_types", {}),
            "inferred_subclasses": onto.get("inferred_subclasses", []),
        },
        "competency_queries": {p.stem: _read_csv(p) for p in sorted(cq_dir.glob("cq*.csv"))},
        "rules": count_rules(),
        "bn": _read_json(config.RESULTS_DIR / "bn" / "summary.json"),
        "fuzzy": {"rules": FUZZY_RULE_TEXT, "comparison": _read_csv(config.RESULTS_DIR / "fuzzy" / "comparison.csv")},
        "planning": _read_json(config.RESULTS_DIR / "planning" / "summary.json"),
        "hmm": {"comparison": _read_csv(config.RESULTS_DIR / "hmm" / "comparison.csv"),
                "parameters": _read_json(config.RESULTS_DIR / "hmm" / "parameters.json")},
        "scenarios": _read_json(config.RESULTS_DIR / "scenarios" / "summary.json"),
        "evaluation": _read_json(config.RESULTS_DIR / "evaluation" / "summary.json"),
    }


@app.get("/api/figures/{layer}/{name}")
def figure(layer: str, name: str):
    if layer not in {"bn", "fuzzy", "hmm", "evaluation"} or not re.fullmatch(r"[\w\-]+\.png", name):
        raise HTTPException(404)
    path = config.RESULTS_DIR / layer / name
    if not path.exists():
        raise HTTPException(404)
    return FileResponse(path)


# ------------------------------------------------------------------ interactive what-if tools
class BNQuery(BaseModel):
    evidence: dict[str, str] = Field(default_factory=dict)


@app.get("/api/bn")
def bn_structure():
    global _DX
    _DX = _DX or Diagnoser()
    s = network_summary(_DX.model)
    s["states"] = {n: list(_DX.model.get_cpds(n).state_names[n]) for n in s["nodes"]}
    s["cpds"] = {n: cpd_table(_DX.model, n) for n in s["nodes"]}
    return s


@app.post("/api/bn/query")
def bn_query(q: BNQuery):
    global _DX
    _DX = _DX or Diagnoser()
    nodes = set(_DX.model.nodes())
    bad = [k for k in q.evidence if k not in nodes]
    if bad:
        raise HTTPException(400, f"unknown variables {bad}")
    with _LOCK:
        try:
            return {n: _DX.posterior(n, q.evidence) for n in sorted(nodes - set(q.evidence))}
        except Exception as e:  # invalid state names, impossible evidence
            raise HTTPException(400, str(e)) from e


class FuzzyQuery(BaseModel):
    distance: float | None = None
    floor_slip: float | None = None
    payload: float | None = None


@app.post("/api/fuzzy")
def fuzzy_query(q: FuzzyQuery):
    global _FZ
    _FZ = _FZ or FuzzySpeedController()
    with _LOCK:
        return _FZ.compute(q.distance, q.floor_slip, q.payload).to_dict()


class SparqlQuery(BaseModel):
    name: str


@app.get("/api/kg/queries")
def kg_queries():
    return [{"name": p.stem, "sparql": p.read_text(encoding="utf-8")}
            for p in sorted((config.KG_DIR / "queries").glob("cq*.rq"))]


@app.post("/api/kg/query")
def kg_query(q: SparqlQuery):
    """Run a stored competency question (only stored ones: no arbitrary SPARQL from the browser)."""
    path = config.KG_DIR / "queries" / f"{q.name}.rq"
    if not re.fullmatch(r"cq\d+\w*", q.name) or not path.exists():
        raise HTTPException(404, "unknown competency question")
    global _KG
    with _LOCK:
        if _KG is None:
            _KG = Graph()
            _KG.parse(str(config.KG_DIR / "kg_snapshot.ttl"), format="turtle")
        res = _KG.query(path.read_text(encoding="utf-8"))
        cols = [str(v) for v in res.vars]
        return {"name": q.name, "columns": cols, "triples": len(_KG),
                "rows": [{c: _py(r[c]) for c in cols} for r in res]}


# ------------------------------------------------------------------ live sessions
class NewSession(BaseModel):
    scenario_id: str
    seed: int | None = None


class StepRequest(BaseModel):
    override: str | None = None
    faults: list[str] = Field(default_factory=list, description="sensors to drop out from this tick on")
    trace: bool = False


def _session(sid: str) -> dict:
    if sid not in _SESSIONS:
        raise HTTPException(404, "unknown session")
    return _SESSIONS[sid]


def _scenario_payload(s) -> dict:
    return {"id": s.id, "title": s.title, "description": s.description, "ticks": s.ticks,
            "expected": s.expected, "hazards": [h.__dict__ for h in s.hazards]}


@app.post("/api/sessions")
def new_session(req: NewSession):
    scs = _scenarios()
    if req.scenario_id not in scs:
        raise HTTPException(404, "unknown scenario")
    with _LOCK:
        if len(_SESSIONS) >= _MAX_SESSIONS:
            _SESSIONS.pop(next(iter(_SESSIONS)))
        pipe = RoboMindPipeline(scs[req.scenario_id], seed=req.seed)
        sid = uuid.uuid4().hex[:12]
        _SESSIONS[sid] = {"pipeline": pipe, "records": [], "scenario": scs[req.scenario_id]}
        return {"session_id": sid, "scenario": _scenario_payload(scs[req.scenario_id]),
                "snapshot": pipe.sim.snapshot(), "plan": pipe.plan, "wet_cells": sorted(map(list, pipe.sim.wet_cells)),
                "blocked_cells": sorted(map(list, pipe.sim.blocked_cells)), "advisory": ADVISORY}


@app.post("/api/sessions/{sid}/step")
def step(sid: str, req: StepRequest):
    s = _session(sid)
    pipe = s["pipeline"]
    if req.override is not None and req.override not in ACTIONS:
        raise HTTPException(400, f"override must be one of {sorted(ACTIONS)}")
    bad = set(req.faults) - FAULTABLE
    if bad:
        raise HTTPException(400, f"unknown sensors {sorted(bad)}")
    if pipe.sim.t >= s["scenario"].ticks:
        raise HTTPException(409, "scenario finished")
    with _LOCK:
        for sensor in req.faults:   # what-if: inject a sensor dropout from the current tick on
            pipe.sc.sensor_faults.append(SensorFault(sensor, "dropout", pipe.sim.t))
        rec = pipe.step(override=req.override, trace=req.trace)
        rec["injected_faults"] = req.faults
        s["records"].append(rec)
    return {"record": rec, "snapshot_after": pipe.sim.snapshot(), "finished": pipe.sim.t >= s["scenario"].ticks,
            "wet_cells": sorted(map(list, pipe.sim.wet_cells)), "blocked_cells": sorted(map(list, pipe.sim.blocked_cells))}


@app.get("/api/sessions/{sid}")
def session_state(sid: str):
    s = _session(sid)
    run = {"ticks": s["records"]}
    done = [e for e in s["scenario"].expected if e["tick"] < len(s["records"])]
    return {"records": s["records"], "evaluation": evaluate_run(run, done) if done else None,
            "safety_violations": safety_violations(run)}


@app.get("/api/runs/{scenario_id}")
def stored_run(scenario_id: str):
    """Full pre-computed run from scripts/run_scenarios.py (fast replay in the dashboard)."""
    if not re.fullmatch(r"S\d\d", scenario_id):
        raise HTTPException(404)
    data = _read_json(config.RUNS_DIR / f"{scenario_id}.json")
    if data is None:
        raise HTTPException(404, "run scripts/run_scenarios.py first")
    return data


# ------------------------------------------------------------------ built dashboard (optional)
_DIST = config.ROOT / "dashboard" / "dist"
if _DIST.exists():
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="dashboard")
