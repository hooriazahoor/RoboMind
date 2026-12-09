"""Parameter learning for the RoboMind Bayesian network from SYNTHETIC simulator logs.

Two estimators on the same (expert-justified) structure:
  * Maximum likelihood (MLE): relative frequencies. With small data it produces 0/1
    probabilities and leaves unseen parent configurations undefined (pgmpy makes them uniform).
  * Bayesian (BDeu prior, equivalent sample size ESS): pseudo-counts pull estimates towards
    uniform; with little data this avoids overconfident zeros.
"""

from __future__ import annotations

import itertools

import numpy as np
import pandas as pd
from pgmpy.estimators import BayesianEstimator, MaximumLikelihoodEstimator
from pgmpy.models import DiscreteBayesianNetwork

from robomind.diagnosis.bn_model import EDGES, build_model

EXPERT = build_model()
STATE_NAMES = {v: EXPERT.get_cpds(v).state_names[v] for v in EXPERT.nodes()}


def fit(df: pd.DataFrame, estimator: str = "mle", ess: int = 10) -> DiscreteBayesianNetwork:
    m = DiscreteBayesianNetwork(EDGES)
    if estimator == "mle":
        cpds = MaximumLikelihoodEstimator(m, df, state_names=STATE_NAMES).get_parameters()
    elif estimator == "bayes":
        cpds = BayesianEstimator(m, df, state_names=STATE_NAMES).get_parameters(
            prior_type="BDeu", equivalent_sample_size=ess)
    else:
        raise ValueError(estimator)
    m.add_cpds(*cpds)
    return m


def _aligned(model, var: str) -> np.ndarray:
    """CPD values as an array in the EXPERT model's state and parent order.

    pgmpy may sort state names of learned CPDs differently, so values are looked up by name.
    """
    ref = EXPERT.get_cpds(var)
    cpd = model.get_cpds(var)
    parents = list(ref.variables[1:])
    combos = list(itertools.product(*[ref.state_names[p] for p in parents])) if parents else [()]
    return np.array([[cpd.get_value(**{var: s}, **dict(zip(parents, combo))) for combo in combos]
                     for s in ref.state_names[var]])


def cpd_distance(a, b, var: str) -> float:
    """Mean absolute difference between two CPDs of `var` (averaged over all entries)."""
    return float(np.mean(np.abs(_aligned(a, var) - _aligned(b, var))))


def model_distance(a, b) -> float:
    return float(np.mean([cpd_distance(a, b, v) for v in EXPERT.nodes()]))


def count_extreme(model) -> int:
    """Number of CPD entries that are exactly 0 or 1 (overconfident estimates)."""
    return int(sum(np.sum((model.get_cpds(v).get_values() == 0) | (model.get_cpds(v).get_values() == 1))
                   for v in model.nodes()))
