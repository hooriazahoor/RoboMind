"""Phase 5 - Bayesian network tests."""

import pytest

from robomind.diagnosis import learning
from robomind.diagnosis.bn_model import (CPT_SOURCES, Diagnoser, build_model, d_separated, evidence_from,
                                         sample_posterior)
from robomind.diagnosis.data import generate

CLEAR = {"ZoneTraffic": "vehicle_only", "WetReport": "no", "CameraPerson": "no", "LidarObstacle": "no",
         "BeaconForklift": "no", "WheelSlip": "no"}


@pytest.fixture(scope="module")
def dx():
    return Diagnoser()


def test_at_least_8_nodes_valid_model_and_every_cpd_has_a_source():
    m = build_model()
    assert len(m.nodes()) >= 8 and m.check_model()
    assert set(CPT_SOURCES) == set(m.nodes())


def test_person_evidence_raises_person_posterior(dx):
    both = dx.diagnose({**CLEAR, "CameraPerson": "yes", "LidarObstacle": "yes"})
    assert both["person_in_path"] > 0.8 > dx.diagnose(CLEAR)["person_in_path"]


def test_explaining_away_lidar_fault(dx):
    """Camera sees a person, LiDAR does not: the LiDAR-fault hypothesis becomes more likely."""
    cam_only = {"ZoneTraffic": "shared", "CameraPerson": "yes"}
    contradict = {**cam_only, "LidarObstacle": "no"}
    agree = {**cam_only, "LidarObstacle": "yes"}
    p_contra = dx.posterior("LidarFault", contradict)["yes"]
    assert p_contra > dx.posterior("LidarFault", cam_only)["yes"] > dx.posterior("LidarFault", agree)["yes"]


def test_missing_sensor_is_summed_out_not_treated_as_no(dx):
    without_lidar = {k: v for k, v in CLEAR.items() if k != "LidarObstacle"}
    p_missing = dx.diagnose(without_lidar)["person_in_path"]
    p_no = dx.diagnose(CLEAR)["person_in_path"]
    assert p_missing > p_no   # "no reading" leaves more doubt than "reading says clear"


def test_evidence_mapping_marks_missing_sensors():
    obs = {"camera_status": "ok", "camera_person": False, "camera_person_in_path": None,
           "lidar_status": "missing", "lidar_path_obstacle_m": None, "beacon_status": "ok", "forklift_m": None,
           "odometry_status": "ok", "wheel_slip": False}
    ev, missing = evidence_from(obs, {"classes": ["Corridor", "VehicleOnlyZone"], "hazards": ["WetFloor"]})
    assert "LidarObstacle" not in ev and missing == ["LidarObstacle"]
    assert ev["WetReport"] == "yes" and ev["ZoneTraffic"] == "vehicle_only"


@pytest.mark.parametrize("method", ["likelihood_weighting", "rejection"])
def test_sampling_approximates_exact(dx, method):
    ev = {"CameraPerson": "yes", "LidarObstacle": "yes", "ZoneTraffic": "vehicle_only"}
    exact = dx.posterior("PersonInPath", ev)["yes"]
    approx = sample_posterior(dx.model, "PersonInPath", "yes", ev, 4000, method, seed=42)
    assert abs(approx - exact) < 0.05


def test_d_separation_examples():
    m = build_model()
    assert d_separated(m, "CameraPerson", "LidarFault", [])
    assert not d_separated(m, "CameraPerson", "LidarFault", ["LidarObstacle"])
    assert d_separated(m, "WheelSlip", "WetReport", ["FloorWet"])


def test_learning_recovers_synthetic_world_parameters():
    df = generate(1500, seed=7)
    m = learning.fit(df, "mle")
    p_fault = m.get_cpds("LidarFault").get_value(LidarFault="yes")
    assert abs(p_fault - 0.05) < 0.02          # data generator's true rate (expert assumed 0.02)
    small = learning.fit(df.head(30), "mle")
    assert learning.count_extreme(small) > learning.count_extreme(learning.fit(df.head(30), "bayes"))
