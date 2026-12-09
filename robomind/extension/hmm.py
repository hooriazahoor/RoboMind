"""EXTENSION - Hidden Markov model for temporal person-presence filtering.

Why: the Bayesian network diagnoses one tick at a time. In scenario S08 the camera misses a person
for one tick while the LiDAR cannot see people at all, and a memoryless system "forgets" the person.
An HMM models that people persist on the path from one tick to the next, so a single missed
detection lowers but does not erase the belief.

Model (two hidden states, discrete observations, dt = 0.5 s):
  X_t in {absent, present}  - a person is on the robot's route within 8 m (camera range)
  O_t = (camera, lidar)     - camera in {detect, none, missing}, lidar in {return, none, missing}
  The two sensors are conditionally independent given X_t; a MISSING reading has likelihood 1 for
  both states (it carries no information, it is not evidence of absence - open-world treatment).

Inference: forward filtering (online, used by the pipeline), forward-backward smoothing (offline
review of a log), Viterbi (most likely state sequence).
Learning: supervised maximum likelihood from labelled SYNTHETIC simulator episodes, and Baum-Welch
(EM) from the same episodes with the labels hidden.

EXPERT parameters (EA-12 / EA-13 in docs/assumptions.md) are assumptions, not measured values.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

STATES = ("absent", "present")
CAMERA = ("detect", "none")
LIDAR = ("return", "none")
RANGE_M = 8.0

# EA-12: people step onto an aisle path and stay a few seconds. Mean stay 1/(1-0.9) = 10 ticks = 5 s;
#        mean gap between people on the route 1/0.05 = 20 ticks = 10 s in shared areas.
# EA-13: camera person detector hit rate ~0.9 and false-alarm rate ~0.03 (vendor-typical order of
#        magnitude); LiDAR returns from a person 0.7 (dark clothing, partial occlusion), and returns
#        from something else on the route 0.10 (pallets, racking edges).
EXPERT = {
    "initial": [0.9, 0.1],
    "transition": [[0.95, 0.05],     # from absent  -> (absent, present)
                   [0.10, 0.90]],    # from present -> (absent, present)
    "camera": [[0.03, 0.97],         # P(detect, none | absent)
               [0.90, 0.10]],        # P(detect, none | present)
    "lidar": [[0.10, 0.90],          # P(return, none | absent)
              [0.70, 0.30]],         # P(return, none | present)
}


def encode(obs: dict) -> tuple[str, str]:
    """Turn a simulator observation into the HMM's (camera, lidar) symbols."""
    if obs["camera_status"] != "ok":
        cam = "missing"
    elif obs["camera_person"] and obs["camera_person_in_path"] and (obs["camera_person_m"] or 0) <= RANGE_M:
        cam = "detect"
    else:
        cam = "none"
    if obs["lidar_status"] != "ok":
        lid = "missing"
    elif obs["lidar_path_obstacle_m"] is not None and obs["lidar_path_obstacle_m"] <= RANGE_M:
        lid = "return"
    else:
        lid = "none"
    return cam, lid


@dataclass
class PersonHMM:
    initial: np.ndarray
    transition: np.ndarray
    camera: np.ndarray
    lidar: np.ndarray
    source: str = "expert"

    @classmethod
    def expert(cls) -> "PersonHMM":
        return cls(*(np.array(EXPERT[k], dtype=float) for k in ["initial", "transition", "camera", "lidar"]))

    def to_dict(self) -> dict:
        return {"source": self.source, "initial": self.initial.round(4).tolist(),
                "transition": self.transition.round(4).tolist(), "camera": self.camera.round(4).tolist(),
                "lidar": self.lidar.round(4).tolist()}

    # ---------------------------------------------------------------- emissions
    def likelihood(self, o: tuple[str, str]) -> np.ndarray:
        """P(O_t | X_t) for both states; missing sensors contribute a factor of 1."""
        cam, lid = o
        lk = np.ones(2)
        if cam != "missing":
            lk *= self.camera[:, CAMERA.index(cam)]
        if lid != "missing":
            lk *= self.lidar[:, LIDAR.index(lid)]
        return lk

    # ---------------------------------------------------------------- inference
    def forward(self, seq: list[tuple[str, str]]) -> tuple[np.ndarray, np.ndarray]:
        """Normalised forward messages alpha_t = P(X_t | o_1..t) and per-step scale factors."""
        alpha, scale = np.zeros((len(seq), 2)), np.zeros(len(seq))
        prior = self.initial
        for t, o in enumerate(seq):
            a = prior * self.likelihood(o)
            scale[t] = a.sum()
            alpha[t] = a / scale[t]
            prior = alpha[t] @ self.transition
        return alpha, scale

    def smooth(self, seq: list[tuple[str, str]]) -> np.ndarray:
        """Forward-backward: P(X_t | o_1..T)."""
        alpha, scale = self.forward(seq)
        beta = np.ones((len(seq), 2))
        for t in range(len(seq) - 2, -1, -1):
            beta[t] = self.transition @ (self.likelihood(seq[t + 1]) * beta[t + 1]) / scale[t + 1]
        post = alpha * beta
        return post / post.sum(axis=1, keepdims=True)

    def viterbi(self, seq: list[tuple[str, str]]) -> list[str]:
        logA = np.log(self.transition)
        delta = np.log(self.initial) + np.log(self.likelihood(seq[0]))
        back = []
        for o in seq[1:]:
            cand = delta[:, None] + logA
            back.append(cand.argmax(axis=0))
            delta = cand.max(axis=0) + np.log(self.likelihood(o))
        path = [int(delta.argmax())]
        for b in reversed(back):
            path.append(int(b[path[-1]]))
        return [STATES[s] for s in reversed(path)]

    def log_likelihood(self, seq: list[tuple[str, str]]) -> float:
        return float(np.log(self.forward(seq)[1]).sum())


@dataclass
class PersonTracker:
    """Online forward filter used by the pipeline: one update per tick."""
    model: PersonHMM = field(default_factory=PersonHMM.expert)
    belief: np.ndarray | None = None

    def update(self, obs: dict) -> dict:
        o = encode(obs)
        prior = self.model.initial if self.belief is None else self.belief @ self.model.transition
        lk = self.model.likelihood(o)
        post = prior * lk
        self.belief = post / post.sum()
        return {"observation": {"camera": o[0], "lidar": o[1]}, "predicted_present": round(float(prior[1]), 4),
                "p_present": round(float(self.belief[1]), 4),
                "single_tick_p_present": round(float(_single_tick(self.model, lk)), 4)}


def _single_tick(model: PersonHMM, lk: np.ndarray) -> float:
    """Memoryless baseline: the same sensor model with the stationary prior, no temporal link."""
    A = model.transition
    pi_present = A[0, 1] / (A[0, 1] + A[1, 0])
    p = np.array([1 - pi_present, pi_present]) * lk
    return p[1] / p.sum()


def single_tick_posteriors(model: PersonHMM, seq: list[tuple[str, str]]) -> np.ndarray:
    return np.array([_single_tick(model, model.likelihood(o)) for o in seq])


# -------------------------------------------------------------------- learning
def fit_supervised(episodes: list[dict], alpha: float = 1.0) -> PersonHMM:
    """Maximum likelihood with Laplace smoothing from labelled episodes {'obs': [...], 'states': [...]}."""
    init, trans = np.full(2, alpha), np.full((2, 2), alpha)
    cam, lid = np.full((2, 2), alpha), np.full((2, 2), alpha)
    for ep in episodes:
        s = [STATES.index(x) for x in ep["states"]]
        init[s[0]] += 1
        for a, b in zip(s, s[1:]):
            trans[a, b] += 1
        for x, (c, l) in zip(s, ep["obs"]):
            if c != "missing":
                cam[x, CAMERA.index(c)] += 1
            if l != "missing":
                lid[x, LIDAR.index(l)] += 1
    norm = lambda m: m / m.sum(axis=-1, keepdims=True)
    return PersonHMM(norm(init), norm(trans), norm(cam), norm(lid), source="supervised MLE (synthetic)")


def baum_welch(episodes: list[dict], start: PersonHMM | None = None, iters: int = 30,
               tol: float = 1e-4) -> tuple[PersonHMM, list[float]]:
    """EM on unlabelled observation sequences. Missing readings simply add no emission counts."""
    m = start or PersonHMM(np.array([0.5, 0.5]), np.array([[0.8, 0.2], [0.2, 0.8]]),
                           np.array([[0.2, 0.8], [0.6, 0.4]]), np.array([[0.3, 0.7], [0.6, 0.4]]))
    history = []
    for _ in range(iters):
        init, trans = np.full(2, 1e-3), np.full((2, 2), 1e-3)
        cam, lid = np.full((2, 2), 1e-3), np.full((2, 2), 1e-3)
        ll = 0.0
        for ep in episodes:
            seq = ep["obs"]
            alpha, scale = m.forward(seq)
            ll += float(np.log(scale).sum())
            gamma = m.smooth(seq)
            init += gamma[0]
            for t in range(len(seq) - 1):
                lk = m.likelihood(seq[t + 1])
                beta_next = gamma[t + 1] / np.maximum(alpha[t + 1], 1e-300)   # = beta_{t+1} up to scale
                xi = alpha[t][:, None] * m.transition * (lk * beta_next)[None, :]
                trans += xi / xi.sum()
            for g, (c, l) in zip(gamma, seq):
                if c != "missing":
                    cam[:, CAMERA.index(c)] += g
                if l != "missing":
                    lid[:, LIDAR.index(l)] += g
        norm = lambda x: x / x.sum(axis=-1, keepdims=True)
        m = PersonHMM(norm(init), norm(trans), norm(cam), norm(lid), source="Baum-Welch (synthetic, unlabelled)")
        history.append(ll)
        if len(history) > 1 and abs(history[-1] - history[-2]) < tol * abs(history[-2]):
            break
    if m.camera[1, 0] < m.camera[0, 0]:      # EM is symmetric in the state labels: name 'present' by camera hits
        m = PersonHMM(m.initial[::-1], m.transition[::-1, ::-1], m.camera[::-1], m.lidar[::-1], m.source)
    return m, history
