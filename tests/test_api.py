"""Phase 9 - API returns real backend outputs."""

import pytest
from fastapi.testclient import TestClient

from robomind.api.app import app

client = TestClient(app)


def test_static_endpoints():
    assert client.get("/api/health").json()["ok"]
    w = client.get("/api/world").json()
    assert w["width"] == 24 and len(w["zones"]) == 11
    assert w["nogo_zones"] == ["STAIRS"] and "res_alice" in w["residents"] and w["robot_id"] == "dsr1"
    assert len(client.get("/api/scenarios").json()) == 10
    r = client.get("/api/rules").json()
    assert r["counts"]["distinct_rule_ids"] >= 30 and all(x["text"] for x in r["rules"])


def test_overview_reports_layer_numbers():
    o = client.get("/api/overview").json()
    assert o["ontology"]["classes"] >= 25 and o["ontology"]["consistent"] is True
    assert len(o["competency_queries"]) >= 6
    assert "ADVISORY" in o["advisory"]
    assert o["extension"] == "mdp" and o["mdp"]["monte_carlo"]


def test_session_step_runs_real_pipeline_and_vetoes_unsafe_override():
    sid = client.post("/api/sessions", json={"scenario_id": "S10"}).json()["session_id"]
    rec = client.post(f"/api/sessions/{sid}/step", json={"override": "proceed"}).json()["record"]
    assert rec["decision"]["action"] in {"wait", "stop"}
    assert any(c["id"] == "override_vetoed" for c in rec["decision"]["conflicts"])
    assert rec["prolog"]["action_proof"]["kind"] == "rule"


def test_fault_injection_degrades_perception():
    sid = client.post("/api/sessions", json={"scenario_id": "S01"}).json()["session_id"]
    rec = client.post(f"/api/sessions/{sid}/step", json={"faults": ["lidar"]}).json()["record"]
    assert rec["observation"]["lidar_status"] == "missing"
    assert "lidar" in rec["decision"]["info_needed"] and rec["decision"]["speed_mps"] <= 0.2


def test_session_exposes_mdp_extension():
    sid = client.post("/api/sessions", json={"scenario_id": "S05"}).json()["session_id"]
    rec = client.post(f"/api/sessions/{sid}/step", json={}).json()["record"]
    assert rec["mdp"]["advice"] == "charge_first" and rec["mdp"]["p_direct"] < 0.9
    assert rec["decision"]["action"] == "recharge"
    assert client.get("/api/figures/mdp/battery_sweep.png").status_code == 200


def test_what_if_tools():
    post = client.post("/api/bn/query", json={"evidence": {"CameraPerson": "yes", "LidarObstacle": "no"}}).json()
    assert 0 < post["PersonInPath"]["yes"] < 1
    assert client.post("/api/bn/query", json={"evidence": {"Nope": "yes"}}).status_code == 400
    fz = client.post("/api/fuzzy", json={"distance": 1.0, "floor_slip": 0.1, "payload": 1}).json()
    assert fz["speed_mps"] < 0.4 and fz["fired"]
    cq = client.post("/api/kg/query", json={"name": "cq01_hazardous_zones"}).json()
    assert cq["rows"]
    assert client.post("/api/kg/query", json={"name": "../secrets"}).status_code == 404


def test_bad_inputs_are_rejected():
    assert client.post("/api/sessions", json={"scenario_id": "S99"}).status_code == 404
    sid = client.post("/api/sessions", json={"scenario_id": "S01"}).json()["session_id"]
    assert client.post(f"/api/sessions/{sid}/step", json={"override": "fly"}).status_code == 400
    assert client.post(f"/api/sessions/{sid}/step", json={"faults": ["brakes"]}).status_code == 400
