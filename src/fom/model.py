"""Instance generation and common sample paths used by every policy."""
from bisect import bisect_left
from dataclasses import dataclass
from typing import Optional

import numpy as np
from scipy.stats import truncnorm

from . import nyc

EPS = 1e-5


@dataclass
class Graph:
    weights: np.ndarray
    rates: np.ndarray
    means: np.ndarray
    mapping: Optional[np.ndarray] = None


@dataclass
class Path:
    types: list
    durations: list
    candidates: list


def synthetic(case, rng):
    """Generate symmetric weights and normalized type probabilities."""
    m = case.m
    rng.random_sample((m, m))  # Reserve the dense initialization draws.
    rows, cols = np.triu_indices(m)
    # One density draw and one truncated-normal quantile per edge.
    draws = rng.random_sample((len(rows), 2))[:, 1]
    values = truncnorm.ppf(draws, -1 / case.sigma, np.inf, loc=1, scale=case.sigma)
    weights = np.empty((m, m))
    weights[rows, cols] = weights[cols, rows] = values
    rates = rng.uniform(case.rmin, 1, m)
    return weights, rates / rates.sum()


def make_graph(case, py_rng, data=None):
    """Use a common synthetic graph for each grid setting across replications."""
    rng = np.random.RandomState(0)
    mapping = None
    if case.factor is None:
        weights, rates = synthetic(case, rng)
    else:
        rates, mapping = data[case.m]
        weights = nyc.weights(mapping, case.factor)

    if case.delta is not None:
        means = np.full(case.m, case.d)
    else:
        if case.distribution == "geo":
            means = rng.uniform(1, case.d, case.m)
        elif case.distribution == "uni":
            means = rng.randint(1, case.d + 1, case.m)
        elif case.distribution == "poi":
            # Section 6.1.3 bounds the Poisson means. Individual draws may be zero.
            means = np.array([py_rng.uniform(1, case.d) for _ in range(case.m)])
        else:
            raise ValueError(case.distribution)
        low, high = py_rng.sample(range(case.m), 2)
        means[low] = 1
        means[high] = case.d
    return Graph(weights, rates, means, mapping)


def sample_path(graph, case, horizon, rng):
    """Arrival and departure draws alternate. Availability includes the final period."""
    cdf = (graph.rates.cumsum() + EPS).tolist()
    types, durations, candidates = [], [], []
    alive = []
    for t in range(horizon):
        v = bisect_left(cdf, rng.random_sample())
        mean = graph.means[v]
        if case.distribution == "geo":
            duration = rng.geometric(1 / mean)
        elif case.distribution == "uni":
            b = case.delta or 1
            duration = rng.randint(mean - b, mean + b + 1)
        else:
            duration = rng.poisson(mean)
        alive = [i for i in alive if i + durations[i] >= t]
        candidates.append(tuple(alive))
        types.append(v)
        durations.append(int(duration))
        alive.append(t)
    return Path(types, durations, candidates)
