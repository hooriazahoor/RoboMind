"""Extension - person-presence hidden Markov model."""

import itertools

import numpy as np
import pytest

from robomind.extension.hmm import STATES, PersonHMM, PersonTracker, baum_welch, encode, fit_supervised
from robomind.extension.hmm_data import generate_episodes

SEQ = [("detect", "none"), ("detect", "return"), ("none", "none"), ("missing", "none"), ("none", "return")]


@pytest.fixture(scope="module")
def episodes():
    return generate_episodes(150, seed=11)


def brute_joint(m: PersonHMM, seq):
    """P(x_1..T, o_1..T) for every state sequence, by enumeration."""
    out = {}
    for xs in itertools.product(range(2), repeat=len(seq)):
        p = m.initial[xs[0]] * m.likelihood(seq[0])[xs[0]]
        for t in range(1, len(seq)):
            p *= m.transition[xs[t - 1], xs[t]] * m.likelihood(seq[t])[xs[t]]
        out[xs] = p
    return out


def test_smoother_and_viterbi_match_enumeration():
    m = PersonHMM.expert()
    joint = brute_joint(m, SEQ)
    z = sum(joint.values())
    exact = [sum(p for xs, p in joint.items() if xs[t] == 1) / z for t in range(len(SEQ))]
    assert np.allclose(m.smooth(SEQ)[:, 1], exact)
    best = max(joint, key=joint.get)
    assert m.viterbi(SEQ) == [STATES[s] for s in best]
    assert m.log_likelihood(SEQ) == pytest.approx(np.log(z))


def test_filter_matches_enumeration_at_last_step():
    m = PersonHMM.expert()
    joint = brute_joint(m, SEQ)
    z = sum(joint.values())
    assert m.forward(SEQ)[0][-1, 1] == pytest.approx(sum(p for xs, p in joint.items() if xs[-1] == 1) / z)


def test_missing_reading_is_not_evidence_of_absence():
    m = PersonHMM.expert()
    alpha, _ = m.forward([("detect", "return"), ("missing", "missing")])
    predicted = alpha[0] @ m.transition
    assert alpha[1] == pytest.approx(predicted)


def test_belief_persists_through_one_missed_detection():
    tr = PersonTracker()
    obs = dict(camera_status="ok", camera_person=True, camera_person_in_path=True, camera_person_m=3.0,
               lidar_status="ok", lidar_path_obstacle_m=None)
    for _ in range(4):
        tr.update(obs)
    r = tr.update({**obs, "camera_person": False, "camera_person_in_path": None, "camera_person_m": None})
    assert r["single_tick_p_present"] < 0.05 < 0.2 <= r["p_present"]


def test_encode_uses_open_world_symbols():
    o = dict(camera_status="missing", camera_person=None, camera_person_in_path=None, camera_person_m=None,
             lidar_status="ok", lidar_path_obstacle_m=9.5)
    assert encode(o) == ("missing", "none")       # 9.5 m is beyond the 8 m state range


def test_supervised_learning_recovers_simulator_camera_rates(episodes):
    m = fit_supervised(episodes)
    assert m.camera[1, 0] == pytest.approx(0.93, abs=0.06)       # simulator camera TPR 0.93
    assert m.camera[0, 0] < 0.05                                 # simulator FPR 0.03 (half in path)
    assert m.transition[1, 1] > 0.6                              # people persist across ticks


def test_baum_welch_increases_likelihood_and_matches_supervised(episodes):
    m, hist = baum_welch([{"obs": e["obs"]} for e in episodes])
    assert all(b >= a - 1e-6 for a, b in zip(hist, hist[1:]))
    sup = fit_supervised(episodes)
    assert m.camera[1, 0] == pytest.approx(sup.camera[1, 0], abs=0.08)
    assert m.transition[1, 1] == pytest.approx(sup.transition[1, 1], abs=0.1)


def test_pipeline_feeds_hmm_into_rules():
    from robomind.integration.pipeline import run_scenario
    from robomind.sim.scenario import load_all
    run = run_scenario({s.id: s for s in load_all()}["S08"])
    miss = [r for r in run["ticks"] if r["hmm"] and r["hmm"]["observation"]["camera"] == "none"
            and r["ground_truth"]["person_in_path"]]
    assert miss, "S08 contains a tick where the camera misses the person"
    for r in miss:
        assert r["hmm"]["p_present"] >= 0.2 > r["hmm"]["single_tick_p_present"]
        assert r["decision"]["action"] != "proceed"
        assert any(p["name"].startswith("person_track") for p in r["explanation"]["probabilities"])
