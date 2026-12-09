"""Run the HermiT description-logic reasoner on the RoboMind ontology plus a situation ABox.

The result separates what was *asserted* from what HermiT *inferred*, so the report and the
explanations can name inferred classifications precisely. Results are cached on disk (keyed by
the situation), because starting Java takes a few seconds.
"""

from __future__ import annotations

import hashlib
import io
import json
import time
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict, dataclass, field

import owlready2
from owlready2 import OwlReadyInconsistentOntologyError, Thing, World, sync_reasoner_hermit

from robomind import config

IRI = "http://robomind.local/onto#"
TRACKED_PROPERTIES = ["connectedTo", "hasCapability", "recoveredBy", "mitigatedBy", "locatedIn", "isSensorOf"]
_CACHE_DIR = config.RUNS_DIR / "reasoner_cache"


@dataclass
class Situation:
    """Scenario facts added to the base ABox before reasoning."""
    battery_pct: float | None = None
    robot_zone: str | None = None
    hazards: list[dict] = field(default_factory=list)   # [{"type": "WetFloor", "zone": "HALL_W"}]
    faults: list[str] = field(default_factory=list)     # ["LidarFault", ...]
    charger_available: bool = True

    def key(self) -> str:
        """Cache key: the situation plus the ontology file contents (rebuilds invalidate the cache)."""
        owl = (config.ONTOLOGY_DIR / "robomind.owl").read_bytes()
        payload = json.dumps(asdict(self), sort_keys=True).encode() + owl
        return hashlib.sha1(payload).hexdigest()[:16]


@dataclass
class ReasonerResult:
    consistent: bool
    reasoner: str
    seconds: float
    inferred_types: dict[str, list[str]]          # individual -> classes inferred (not asserted)
    inferred_subclasses: dict[str, list[str]]     # class -> superclasses inferred (TBox)
    inferred_triples: list[list[str]]             # [s, p, o] not asserted
    types: dict[str, list[str]]                   # individual -> all named classes (asserted + inferred)
    log: str = ""
    error: str = ""
    inferred_owl: str = ""                        # path of the saved, materialised ontology

    def to_dict(self) -> dict:
        return asdict(self)


def _named(classes) -> set[str]:
    return {c.name for c in classes if isinstance(c, owlready2.ThingClass)}


def _triples(onto) -> set[tuple[str, str, str]]:
    out = set()
    for pname in TRACKED_PROPERTIES:
        prop = onto[pname]
        for s, o in prop.get_relations():
            out.add((s.name, pname, o.name))
    return out


def reason(situation: Situation | None = None, use_cache: bool = True, save_inferred: str | None = None) -> ReasonerResult:
    situation = situation or Situation()
    cache = _CACHE_DIR / f"{situation.key()}.json"
    inferred_path = cache.with_suffix(".owl")
    if use_cache and cache.exists() and inferred_path.exists() and not save_inferred:
        return ReasonerResult(**json.loads(cache.read_text(encoding="utf-8")))

    java = config.java_path()
    if not java:
        raise RuntimeError("Java not found: HermiT needs Java (install Protégé into tools/ or a JDK).")
    owlready2.JAVA_EXE = java

    world = World()
    onto = world.get_ontology(str(config.ONTOLOGY_DIR / "robomind.owl")).load()
    with onto:
        _add_situation(onto, situation)

    individuals = list(onto.individuals())
    asserted_types = {i.name: _named(i.is_a) for i in individuals}
    asserted_ancestors = {i.name: {a.name for c in i.is_a if isinstance(c, owlready2.ThingClass)
                                   for a in c.ancestors()} for i in individuals}
    asserted_super = {c.name: _named(c.is_a) for c in onto.classes()}
    before = _triples(onto)

    buf = io.StringIO()
    start = time.perf_counter()
    try:
        with redirect_stdout(buf), redirect_stderr(buf):
            sync_reasoner_hermit(world, infer_property_values=True, debug=1)
        consistent, error = True, ""
    except OwlReadyInconsistentOntologyError as exc:
        consistent, error = False, f"{type(exc).__name__}: HermiT found the ontology inconsistent {exc}".strip()
    seconds = round(time.perf_counter() - start, 2)

    inferred_types, types = {}, {}
    inferred_sub, triples = {}, []
    if consistent:
        for i in individuals:
            # every named class the individual now belongs to (inferred types and their ancestors,
            # e.g. STAIRS: NoGoZone and, through the inferred NoGoZone ⊑ HazardousZone, HazardousZone)
            entailed = {a.name for c in i.is_a if isinstance(c, owlready2.ThingClass) for a in c.ancestors()}
            new = sorted(entailed - asserted_types[i.name] - asserted_ancestors[i.name] - {"Thing"})
            if new:
                inferred_types[i.name] = new
            types[i.name] = sorted(entailed - {"Thing"})
        for c in onto.classes():
            new = sorted(_named(c.is_a) - asserted_super[c.name] - {"Thing"})
            if new:
                inferred_sub[c.name] = new
        triples = sorted([list(t) for t in _triples(onto) - before])
        inferred_path.parent.mkdir(parents=True, exist_ok=True)
        # world.save (not onto.save): owlready2 stores HermiT's inferences in a separate
        # graph, and only the whole world contains asserted + inferred triples together.
        world.save(file=str(inferred_path), format="rdfxml")
        if save_inferred:
            world.save(file=save_inferred, format="rdfxml")

    result = ReasonerResult(consistent, "HermiT (via owlready2)", seconds, inferred_types, inferred_sub,
                            triples, types, buf.getvalue().strip()[-4000:], error,
                            str(inferred_path) if consistent else "")
    if consistent:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(result.to_dict(), indent=1), encoding="utf-8")
    return result


def _add_situation(onto, s: Situation) -> None:
    robot = onto[config.load_settings()["robot"]["id"]]
    if s.battery_pct is not None:
        robot.batteryLevel = float(s.battery_pct)
    if s.robot_zone:
        robot.currentZone = onto[s.robot_zone]
    for k, h in enumerate(s.hazards):
        hz = onto[h["type"]](f"hazard_{h['type'].lower()}_{h['zone'].lower()}_{k}")
        onto[h["zone"]].hasHazard.append(hz)
    for k, f in enumerate(s.faults):
        robot.hasFault.append(onto[f](f"fault_{f.lower()}_{k}"))
    onto["charger_1"].isOperational = bool(s.charger_available)


def check_inconsistency_detection() -> ReasonerResult:
    """Deliberately assert an individual as both Robot and Human (declared disjoint).

    Used by the tests and the report to show that HermiT really checks consistency.
    """
    java = config.java_path()
    owlready2.JAVA_EXE = java
    world = World()
    onto = world.get_ontology(str(config.ONTOLOGY_DIR / "robomind.owl")).load()
    with onto:
        bad = onto["DomesticServiceRobot"]("impostor")
        bad.is_a.append(onto["Resident"])
    buf = io.StringIO()
    try:
        with redirect_stdout(buf), redirect_stderr(buf):
            sync_reasoner_hermit(world, debug=1)
        return ReasonerResult(True, "HermiT (via owlready2)", 0, {}, {}, [], {}, buf.getvalue())
    except OwlReadyInconsistentOntologyError as exc:
        return ReasonerResult(False, "HermiT (via owlready2)", 0, {}, {}, [], {}, buf.getvalue()[-2000:],
                              f"{type(exc).__name__}: HermiT found the ontology inconsistent {exc}".strip())
