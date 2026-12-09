# Assignment extension

## Status — blocker B2 (needs the team's confirmation)

The assignment lists five extensions, selected by the last digit of the team leader's roll number:
hidden Markov model, Markov decision process, non-monotonic revision, explainability, and
conflict resolution. The digit → extension table was not in the PDF we have, so the mapping is
**unconfirmed**.

Decision taken so we could keep working: implement the **hidden Markov model** as a configurable
extension (`config/settings.yaml → extension.selected: hmm`). Integration testing (scenario S08)
had shown a concrete need for it. Set `extension.selected: none` to run the core system alone.
**If the mapped extension is different, tell us and we will build that one.** The table below
shows what the core system already contains for each option.

| Extension option | Already in the core system | What a dedicated extension would add |
|---|---|---|
| Hidden Markov model | **implemented** — `robomind/extension/` | — |
| Markov decision process | — | value iteration over (zone, battery, holding) for route/charge choices; compare with the PDDL plan |
| Non-monotonic revision | defaults + exceptions r21–r29; supervisor-override revision r48/r49/r57/r58; persistence r56 | belief-revision operator over the KG with a revision log and an AGM-style priority order |
| Explainability | proof trees (`prove/2`), why / how / why-not, `explanation.py` naming rules, axioms, posteriors, fuzzy rules | contrastive "what would have to change" explanations and an explanation-quality user study |
| Conflict resolution | `arbiter.py`: 8 conflict types, safety-dominance policy | argumentation framework (attack graph) with grounded semantics |

## The HMM extension

**Problem.** The Bayesian network diagnoses each tick on its own. In S08 the camera misses a worker
for one tick while the LiDAR is blind to people (`miss_persons` fault). The memoryless system
then returned to 1.43 m/s with the worker 1.76 m ahead. Rule r56 (a sighting persists for 3 ticks)
patched this heuristically. The HMM gives the principled version: belief carried over time with a
calibrated probability.

**Model.** Hidden state X_t ∈ {absent, present}: a person is on the robot's route within 8 m.
Observations: camera ∈ {detect, none, missing} and LiDAR ∈ {return, none, missing}. The two sensors
are conditionally independent given X_t. A missing reading has likelihood 1 for both states, so it
carries no information (open-world treatment). It is never read as "no person". Expert parameters
EA-12 and EA-13 are in docs/assumptions.md.

**Algorithms** (`robomind/extension/hmm.py`):
- forward filtering (online), forward–backward smoothing and Viterbi; tests check all three
  against brute-force enumeration (`tests/test_hmm.py`);
- supervised MLE with Laplace smoothing;
- Baum–Welch EM on unlabelled sequences (missing readings add no counts).

**Integration.** Each tick, `PersonTracker.update(obs)` produces P(person on path). It reaches Prolog as
`prob(person_track, P)`, and rule **r59** derives `person_possible` when P ≥ 0.2. That fact feeds
`person_nearby` (r20) → `abnormal(speed)` (r22) → reduced speed (r29). The explanation shows the
HMM probability next to the BN posteriors.

**Evaluation** (`python scripts/hmm_experiments.py` → `results/hmm/`, SYNTHETIC simulator episodes,
train seed 42 / test seed 43; numbers copied from `results/hmm/comparison.csv`):

| expert parameters, online | flags onset ticks | flags present-but-camera-silent ticks | false flags |
|---|---|---|---|
| single tick (no memory) | 0.970 | 0.804 | 0.018 |
| HMM filter | 0.871 | 0.891 | 0.031 |
| union (camera rule + single + filter) — **what the pipeline does** | 0.970 | 0.891 | 0.038 |

- The filter adds persistence: more ticks flagged while a present person goes undetected. It also
  adds onset lag and roughly double the false flags (the belief decays slowly after a person leaves).
  The union keeps the camera rule's fast onset and the filter's persistence, at the cost of more
  false flags. That cost costs throughput, not safety.
- Learned parameters (supervised and Baum–Welch agree within about 0.02) give better-calibrated filters
  (Brier 0.0086 vs 0.0103) and fewer false flags (0.012 vs 0.031). The expert value
  P(LiDAR return | absent) = 0.10 is far above the synthetic world's 0.006, because the simulated
  aisles contain few non-person obstacles. We keep the conservative expert value until real logs exist.
- S08 replay (`results/hmm/s08_trace.csv`): at tick 5 the camera misses the worker. The single-tick
  posterior falls to 0.017 and the BN to 0.0001; the HMM filter keeps 0.217 ≥ 0.2, so r59 holds the
  robot at reduced speed independently of r56.

**Limitations.** It tracks one person and only within the route corridor. It has no distance state,
so r56 still supplies the estimated distance. Parameters are expert or synthetic, not fitted to
site logs. Constant transition probabilities ignore zone type (a shared zone should have a higher
P(absent → present)).
