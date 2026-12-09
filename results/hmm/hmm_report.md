# Extension: hidden Markov model for person presence

**SYNTHETIC data** - 300 training and 200 test episodes from the warehouse simulator
(24 ticks each; seeds 42 / 43). Test set: 588 person-present ticks,
101 onset ticks, 46 ticks where a person stays on the path but the camera reports nothing.
Expert parameters are assumptions EA-12/EA-13 (docs/assumptions.md).

Online methods 'flag' a tick when the camera detects a person on the path (rule r3) or the
probability is >= the precaution threshold 0.2 (rules r7 / r59). Offline methods use 0.5.

| parameters | method | online | accuracy@0.5 | brier | flag_rate_onset | flag_rate_present_no_camera_hit | false_flag_rate |
|---|---|---|---|---|---|---|---|
| expert | single-tick (no memory) | True | 0.981 | 0.0145 | 0.97 | 0.804 | 0.0176 |
| expert | HMM filter | True | 0.9877 | 0.0103 | 0.871 | 0.891 | 0.0306 |
| expert | union: camera rule + single + filter | True | 0.9854 | 0.0127 | 0.97 | 0.891 | 0.0375 |
| expert | HMM smoother (offline) | False | 0.991 | 0.0063 | 0.832 | 0.783 | 0.0031 |
| expert | Viterbi (offline) | False | 0.991 | 0.009 | 0.832 | 0.783 | 0.0031 |
| supervised MLE | single-tick (no memory) | True | 0.9821 | 0.0125 | 0.97 | 0.804 | 0.0176 |
| supervised MLE | HMM filter | True | 0.9883 | 0.0086 | 0.871 | 0.826 | 0.0119 |
| supervised MLE | union: camera rule + single + filter | True | 0.9812 | 0.0107 | 0.97 | 0.826 | 0.0185 |
| supervised MLE | HMM smoother (offline) | False | 0.995 | 0.0048 | 0.941 | 0.935 | 0.0036 |
| supervised MLE | Viterbi (offline) | False | 0.995 | 0.005 | 0.941 | 0.935 | 0.0036 |
| Baum-Welch | single-tick (no memory) | True | 0.981 | 0.0129 | 0.97 | 0.804 | 0.0176 |
| Baum-Welch | HMM filter | True | 0.989 | 0.0087 | 0.871 | 0.826 | 0.0116 |
| Baum-Welch | union: camera rule + single + filter | True | 0.9858 | 0.0112 | 0.97 | 0.826 | 0.0185 |
| Baum-Welch | HMM smoother (offline) | False | 0.995 | 0.0049 | 0.941 | 0.935 | 0.0036 |
| Baum-Welch | Viterbi (offline) | False | 0.995 | 0.005 | 0.941 | 0.935 | 0.0036 |

## Learned vs expert parameters

| parameter | expert | supervised MLE | Baum-Welch (no labels) |
|---|---|---|---|
| P(present -> present) | 0.900 | 0.802 | 0.788 |
| P(absent -> present) | 0.050 | 0.025 | 0.027 |
| P(camera detect / present) | 0.900 | 0.926 | 0.945 |
| P(camera detect / absent) | 0.030 | 0.011 | 0.007 |
| P(LiDAR return / present) | 0.700 | 0.733 | 0.731 |
| P(LiDAR return / absent) | 0.100 | 0.007 | 0.006 |

Baum-Welch converged in 7 iterations (log-likelihood -6427.7 -> -2233.4).

## S08 replay inside the integrated pipeline (expert parameters)

| tick | truth_person_m | camera | lidar | single_tick_p | hmm_filter_p | bn_p_person | decision |
|---|---|---|---|---|---|---|---|
| 0 | 4.0 | detect | none | 0.8333 | 0.5263 | 0.0242 | slow@0.8 |
| 1 | 3.6 | detect | none | 0.8333 | 0.9082 | 0.0242 | slow@0.8 |
| 2 | 3.2 | detect | none | 0.8333 | 0.9788 | 0.0242 | slow@0.8 |
| 3 | 2.8 | detect | none | 0.8333 | 0.9868 | 0.0242 | slow@0.8 |
| 4 | 2.4 | detect | none | 0.8333 | 0.9876 | 0.0242 | slow@0.8 |
| 5 | 2.0 | none | none | 0.0169 | 0.2167 | 0.0001 | slow@0.635 |
| 6 | 1.6825 | detect | none | 0.8333 | 0.7536 | 0.0242 | stop@0.0 |
| 7 | 1.6825 | detect | none | 0.8333 | 0.9571 | 0.0242 | stop@0.0 |

![example](example_episode.png)
