"""Phase 3 - ontology (HermiT) and knowledge graph (SPARQL) tests.

HermiT runs in Java; results are cached in runs/reasoner_cache so repeated runs are fast.
"""

import pytest
from rdflib import OWL, RDF, Graph, URIRef

from robomind import config
from robomind.kg.graph import KnowledgeGraph
from robomind.ontology.reasoner import Situation, check_inconsistency_detection, reason

RM = "http://robomind.local/onto#"
pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def asserted():
    g = Graph()
    g.parse(str(config.ONTOLOGY_DIR / "robomind.owl"), format="xml")
    return g


@pytest.fixture(scope="module")
def low_battery_wet():
    return reason(Situation(battery_pct=19.0, hazards=[{"type": "WetFloor", "zone": "HALL_W"}],
                            faults=["LidarFault"]))


def test_at_least_25_named_classes(asserted):
    classes = {c for c in asserted.subjects(RDF.type, OWL.Class) if str(c).startswith(RM)}
    assert len(classes) >= 25, len(classes)


def test_ontology_is_consistent(low_battery_wet):
    assert low_battery_wet.consistent


@pytest.mark.parametrize("individual, cls", [
    ("D_BATH", "NarrowPassage"),              # data restriction hasWidth < 1.2
    ("HALL_W", "HazardousZone"),              # existential restriction hasHazard some Hazard
    ("STAIRS", "NoGoZone"),                   # hasHazard some DropOff
    ("dsr1", "LowBatteryRobot"),              # data restriction batteryLevel < 20
    ("dsr1", "DegradedRobot"),                # hasFault some Fault
    ("laundry_basket", "HeavyLoadItem"),      # massKg >= 5
    ("KITCHEN", "ResidentActivityZone"),      # hasValue restriction
    ("HALL_E", "TransitZone"),                # hasValue restriction
])
def test_inferred_classification_was_not_asserted(asserted, low_battery_wet, individual, cls):
    assert cls in low_battery_wet.inferred_types.get(individual, [])
    assert (URIRef(RM + individual), RDF.type, URIRef(RM + cls)) not in asserted


def test_tbox_classification(low_battery_wet):
    assert "SafetyCriticalFault" in low_battery_wet.inferred_subclasses["LidarFault"]
    assert "HazardousZone" in low_battery_wet.inferred_subclasses["NoGoZone"]


def test_hallway_is_not_narrow():
    res = reason(Situation(battery_pct=60.0))
    assert "NarrowPassage" not in res.types["HALL_W"]
    assert "LowBatteryRobot" not in res.types["dsr1"]


def test_reasoner_detects_inconsistency():
    assert check_inconsistency_detection().consistent is False


def test_kg_runtime_queries_use_inferences(low_battery_wet):
    kg = KnowledgeGraph(low_battery_wet.inferred_owl)
    ctx = kg.zone_context("HALL_W")
    assert "HazardousZone" in ctx["classes"] and ctx["mitigations"] == ["act_slow_down"]
    assert ctx["resident_activity"] is False
    assert "NarrowPassage" in kg.zone_context("D_BATH")["classes"]
    assert kg.nogo_zones() == ["STAIRS"]
    assert "KITCHEN" in kg.activity_zones() and "HALL_W" not in kg.activity_zones()
    adj = kg.adjacency()
    assert "HALL_W" in adj["DOCK"] and "DOCK" in adj["HALL_W"]   # symmetric
    assert kg.recovery_actions("LidarFault") == ["act_request_assistance", "act_slow_down"]


def test_charger_out_of_service_is_not_operational():
    kg = KnowledgeGraph(reason(Situation(charger_available=False)).inferred_owl)
    assert kg.charger_operational() == (False, None)


def test_competency_queries_return_results():
    from scripts.run_competency_queries import run_all  # noqa: E402
    results = run_all()
    answered = [k for k, rows in results.items() if rows]
    assert len(answered) >= 6, answered
