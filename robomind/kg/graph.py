"""RDF knowledge graph (rdflib) built on HermiT's *inferred* ontology.

Contents:
  * TBox + home ABox + everything HermiT inferred (zone classes, recoveries, ...)
  * zones, household objects, observations (one node per sensor reading) and mission logs

The decision pipeline uses the `zone_context`, `adjacency`, `blocked_zones`, `nogo_zones`,
`charger_operational` and `recovery_actions` SPARQL queries at run time, so the knowledge graph
directly feeds the rules, the planner and the MDP. The competency questions for the report live
in knowledge_graph/queries.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from rdflib import RDF, Graph, Literal, Namespace, URIRef
from rdflib.namespace import XSD

from robomind import config

RM = Namespace("http://robomind.local/onto#")
PREFIXES = """PREFIX rm: <http://robomind.local/onto#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
"""

SENSOR_IRIS = {"lidar": "lidar_1", "camera": "camera_1", "pet_tag": "pet_tag_1", "battery": "bms_1",
               "odometry": "odometry_1"}


class KnowledgeGraph:
    def __init__(self, inferred_owl: str | Path):
        self.dynamic = Graph()      # observations, missions, logs, decisions (survive re-reasoning)
        self.reload_ontology(inferred_owl)

    def reload_ontology(self, inferred_owl: str | Path) -> None:
        """Swap in a newly classified ontology (e.g. after a fault or battery change) and keep
        every dynamic triple logged so far."""
        self.g = Graph()
        self.g.parse(str(inferred_owl), format="xml")
        self.g.bind("rm", RM)
        for t in self.dynamic:
            self.g.add(t)

    def _add(self, triple) -> None:
        self.g.add(triple)
        self.dynamic.add(triple)

    # ------------------------------------------------------------------ writing
    def add_mission(self, scenario_id: str, mission: list[dict]) -> None:
        m = RM[f"mission_{scenario_id}"]
        self._add((m, RDF.type, RM.Mission))
        self._add((m, RM.inScenario, Literal(scenario_id)))
        for k, task in enumerate(mission):
            t = RM[f"task_{scenario_id}_{k}"]
            cls = RM.FetchTask if task["type"] == "deliver" else RM.PlaceTask
            self._add((t, RDF.type, cls))
            self._add((m, RM.hasTask, t))
            self._add((t, RM.involvesItem, RM[task["item"]]))
            self._add((t, RM.targetZone, RM[task["to"]]))
            if task.get("handover_to"):
                self._add((t, RM.recipient, RM[task["handover_to"]]))

    def add_observation(self, scenario_id: str, obs: dict) -> None:
        """One Observation node per sensor reading, including *missing* readings."""
        readings = {
            "lidar": (obs["lidar_status"], obs["lidar_path_obstacle_m"], None),
            "camera": (obs["camera_status"], obs["camera_person_m"] if obs["camera_person"] else None, obs["camera_conf"]),
            "pet_tag": (obs["pet_tag_status"], obs["pet_m"], None),
            "battery": (obs["battery_status"], obs["battery_pct"], None),
            "odometry": (obs["odometry_status"], None if obs["wheel_slip"] is None else float(obs["wheel_slip"]), None),
        }
        for sensor, (status, value, conf) in readings.items():
            o = RM[f"obs_{scenario_id}_{obs['tick']}_{sensor}"]
            self._add((o, RDF.type, RM.Observation))
            self._add((o, RM.observedBy, RM[SENSOR_IRIS[sensor]]))
            self._add((o, RM.observedIn, RM[obs["zone"]]))
            self._add((o, RM.atTick, Literal(obs["tick"], datatype=XSD.integer)))
            self._add((o, RM.sensorStatus, Literal(status)))
            self._add((o, RM.inScenario, Literal(scenario_id)))
            if value is not None:
                self._add((o, RM.readingValue, Literal(float(value), datatype=XSD.double)))
            if conf is not None:
                self._add((o, RM.confidence, Literal(float(conf), datatype=XSD.double)))

    def add_log_entry(self, scenario_id: str, n: int, event: dict) -> None:
        e = RM[f"log_{scenario_id}_{n}"]
        self._add((e, RDF.type, RM.MissionLogEntry))
        self._add((e, RM.inMission, RM[f"mission_{scenario_id}"]))
        self._add((e, RM.eventType, Literal(event["event"])))
        self._add((e, RM.atTick, Literal(event["tick"], datatype=XSD.integer)))
        if "item" in event:
            self._add((e, RM.involvesItem, RM[event["item"]]))
        if "zone" in event and event["zone"]:
            self._add((e, RM.observedIn, RM[event["zone"]]))

    def add_decision(self, scenario_id: str, tick: int, action: str, justification: str) -> None:
        d = RM[f"decision_{scenario_id}_{tick}"]
        self._add((d, RDF.type, RM.Decision))
        self._add((d, RM.inMission, RM[f"mission_{scenario_id}"]))
        self._add((d, RM.aboutRobot, RM[config.load_settings()["robot"]["id"]]))
        self._add((d, RM.atTick, Literal(tick, datatype=XSD.integer)))
        self._add((d, RM.actionName, Literal(action)))
        self._add((d, RM.justification, Literal(justification)))
        act = {"stop": "act_stop", "slow": "act_slow_down", "wait": "act_wait", "reroute": "act_reroute",
               "recharge": "act_recharge", "abandon": "act_abandon"}.get(action)
        if act:
            self._add((d, RM.recommends, RM[act]))

    # ------------------------------------------------------------------ querying
    def query(self, sparql: str) -> list[dict]:
        if "PREFIX rm:" not in sparql:
            sparql = PREFIXES + sparql
        res = self.g.query(sparql)
        return [{str(k): _py(v) for k, v in row.asdict().items()} for row in res]

    def zone_context(self, zone: str) -> dict:
        """Classes (asserted + inferred), width, resident activity and hazards of one zone."""
        rows = self.query(f"""
            SELECT ?cls WHERE {{ rm:{zone} rdf:type/rdfs:subClassOf* ?cls . FILTER(STRSTARTS(STR(?cls), STR(rm:))) }}""")
        classes = sorted({r["cls"] for r in rows})
        props = self.query(f"""
            SELECT ?w ?act WHERE {{ rm:{zone} rm:hasWidth ?w ; rm:residentActivity ?act . }}""")
        hazards = self.query(f"""
            SELECT ?h ?type ?act WHERE {{
              rm:{zone} rm:hasHazard ?h . ?h rdf:type ?type . FILTER(?type != owl:NamedIndividual)
              OPTIONAL {{ ?h rm:mitigatedBy ?act }} }}""")
        return {
            "zone": zone,
            "classes": classes,
            "width_m": props[0]["w"] if props else None,
            "resident_activity": props[0]["act"] if props else None,
            "hazards": sorted({h["type"] for h in hazards}),
            "mitigations": sorted({h["act"] for h in hazards if h.get("act")}),
        }

    def adjacency(self) -> dict[str, list[str]]:
        rows = self.query("SELECT ?a ?b WHERE { ?a rm:connectedTo ?b }")
        adj: dict[str, set[str]] = {}
        for r in rows:  # connectedTo is symmetric: add both directions explicitly
            adj.setdefault(r["a"], set()).add(r["b"])
            adj.setdefault(r["b"], set()).add(r["a"])
        return {k: sorted(v) for k, v in adj.items()}

    def blocked_zones(self) -> list[str]:
        rows = self.query("SELECT DISTINCT ?z WHERE { ?z rm:hasHazard ?h . ?h rdf:type rm:BlockedPassage }")
        return sorted(r["z"] for r in rows)

    def hazard_zones(self, hazard_type: str) -> list[str]:
        """Zones with a reported hazard of the given class (e.g. WetFloor)."""
        rows = self.query(f"SELECT DISTINCT ?z WHERE {{ ?z rm:hasHazard ?h . ?h rdf:type rm:{hazard_type} }}")
        return sorted(r["z"] for r in rows)

    def nogo_zones(self) -> list[str]:
        """Zones HermiT classifies as NoGoZone (a DropOff hazard): never entered."""
        rows = self.query("SELECT DISTINCT ?z WHERE { ?z rdf:type/rdfs:subClassOf* rm:NoGoZone }")
        return sorted(r["z"] for r in rows)

    def activity_zones(self) -> list[str]:
        rows = self.query("SELECT DISTINCT ?z WHERE { ?z rdf:type/rdfs:subClassOf* rm:ResidentActivityZone }")
        return sorted(r["z"] for r in rows)

    def zone_classes(self) -> dict[str, list[str]]:
        """Named classes of every zone (asserted and inferred), for the MDP's detour model."""
        rows = self.query("""SELECT DISTINCT ?z ?cls WHERE { ?z rdf:type/rdfs:subClassOf* rm:Zone ;
                                                                rdf:type/rdfs:subClassOf* ?cls .
                                                             FILTER(STRSTARTS(STR(?cls), STR(rm:))) }""")
        out: dict[str, set[str]] = {}
        for r in rows:
            out.setdefault(r["z"], set()).add(r["cls"])
        return {k: sorted(v) for k, v in out.items()}

    def charger_operational(self) -> tuple[bool, str | None]:
        rows = self.query("""SELECT ?c ?z WHERE { ?c rdf:type rm:OperationalChargingStation ; rm:locatedIn ?z .
                                                 ?z rdf:type/rdfs:subClassOf* rm:Zone }""")
        return (True, rows[0]["z"]) if rows else (False, None)

    def recovery_actions(self, fault_class: str) -> list[str]:
        rows = self.query(f"""
            SELECT DISTINCT ?act WHERE {{
              ?r owl:onProperty rm:recoveredBy ; owl:hasValue ?act .
              rm:{fault_class} rdfs:subClassOf ?r . }}""")
        return sorted(r["act"] for r in rows)

    def save(self, path: str | Path) -> None:
        self.g.serialize(str(path), format="turtle")


def _py(v):
    if v is None:
        return None
    if isinstance(v, URIRef):
        s = str(v)
        return s.split("#", 1)[1] if "#" in s else s
    v = v.toPython()
    return float(v) if isinstance(v, Decimal) else v
