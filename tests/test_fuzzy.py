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
    speeds = [fc.compute(d, 0.02, 2).speed_mps for d in np.arange(0, 8.01, 0.25)]
    assert all(b >= a - 1e-6 for a, b in zip(speeds, speeds[1:]))


def test_wet_floor_and_heavy_load_reduce_speed(fc):
    base = fc.compute(6, 0.02, 1).speed_mps
    assert fc.compute(6, 0.9, 1).speed_mps < base
    assert fc.compute(6, 0.02, 8).speed_mps < base


def test_near_obstacle_nearly_stops(fc):
    assert fc.compute(0.5, 0.02, 0).speed_mps < 0.07


def test_fuzzy_speed_always_stops_within_gap(fc):
    """Physical sanity: v*0.3 + v^2/1.6 must not exceed the measured gap (d >= 0.5 m)."""
    for d in np.arange(0.3, 8.01, 0.1):
        for slip in (0.0, 0.5, 1.0):
            v = fc.compute(d, slip, 5).speed_mps
            assert v * 0.3 + v * v / 1.6 <= d


def test_smooth_where_crisp_jumps(fc):
    f1, f2 = fc.compute(1.1, 0.01, 0).speed_mps, fc.compute(1.3, 0.01, 0).speed_mps
    c1, c2 = crisp_speed(1.1, 0.01, 0), crisp_speed(1.3, 0.01, 0)
    assert abs(c2 - c1) >= 0.5 and abs(f2 - f1) < 0.2


def test_fired_rules_are_reported_and_missing_input_is_substituted(fc):
    r = fc.compute(None, 0.01, 0)
    assert r.substituted == {"obstacle_distance": 1.2}
    assert r.fired and r.fired[0][1] == max(s for _, s, _ in r.fired)
