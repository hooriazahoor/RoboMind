"""Phase 6 - fuzzy controller tests."""

import numpy as np
import pytest

from robomind.control.fuzzy_speed import RULES, FuzzySpeedController, crisp_speed


@pytest.fixture(scope="module")
def fc():
    return FuzzySpeedController()


def test_minimum_size():
    inputs = {v for _, ante, _ in RULES for v in ante}
    assert len(inputs) >= 3 and len(RULES) >= 12


def test_monotone_in_distance(fc):
    speeds = [fc.compute(d, 0.02, 20).speed_mps for d in np.arange(0, 10.1, 0.5)]
    assert all(b >= a - 1e-6 for a, b in zip(speeds, speeds[1:]))


def test_wet_floor_and_heavy_load_reduce_speed(fc):
    base = fc.compute(8, 0.02, 10).speed_mps
    assert fc.compute(8, 0.9, 10).speed_mps < base
    assert fc.compute(8, 0.02, 90).speed_mps < base


def test_near_obstacle_nearly_stops(fc):
    assert fc.compute(0.5, 0.02, 0).speed_mps < 0.1


def test_fuzzy_speed_always_stops_within_gap(fc):
    """Physical sanity: v*0.3 + v^2/1.6 must not exceed the measured gap (d >= 0.5 m)."""
    for d in np.arange(0.5, 10.1, 0.5):
        for slip in (0.0, 0.5, 1.0):
            v = fc.compute(d, slip, 50).speed_mps
            assert v * 0.3 + v * v / 1.6 <= d


def test_smooth_where_crisp_jumps(fc):
    f1, f2 = fc.compute(1.9, 0.01, 0).speed_mps, fc.compute(2.1, 0.01, 0).speed_mps
    c1, c2 = crisp_speed(1.9, 0.01, 0), crisp_speed(2.1, 0.01, 0)
    assert abs(c2 - c1) >= 0.8 and abs(f2 - f1) < 0.2


def test_fired_rules_are_reported_and_missing_input_is_substituted(fc):
    r = fc.compute(None, 0.01, 0)
    assert r.substituted == {"obstacle_distance": 2.0}
    assert r.fired and r.fired[0][1] == max(s for _, s, _ in r.fired)
