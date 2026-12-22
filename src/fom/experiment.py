"""Tune online policies on training paths and score them on held-out paths."""
import random
from dataclasses import dataclass

import numpy as np

from . import policies
from .design import HG_LEVELS, RCP_RHOS, TUNING_GAMMAS, batch_sizes
from .model import make_graph, sample_path
from .optimization import batch_solver, matching, probabilities, rcp_flows


@dataclass
class SampleSet:
    paths: list
    sam_seeds: np.ndarray
    col_seeds: np.ndarray
    rcp_seeds: np.ndarray


def sample_set(graph, case, horizon, count, instance, *, test):
    """Separate streams by instance, split, and policy. Reuse them across candidates."""
    root = np.random.SeedSequence([1, instance, int(test)])
    arrivals, sam, col, rcp = root.spawn(4)
    rng = np.random.RandomState(arrivals.generate_state(4))
    paths = [sample_path(graph, case, horizon, rng) for _ in range(count)]
    return SampleSet(paths, sam.generate_state(count), col.generate_state(count),
                     rcp.generate_state(count))


def select(training, batch_total, sam_total, col_total, rcp_total, hg_total=None):
    """Evaluate every candidate on the tuning split. Preserve first-max tie breaking."""
    candidates = {
        "BAT": (batch_sizes(training.paths), batch_total),
        "SAM+": (TUNING_GAMMAS, sam_total),
        "COL+": (TUNING_GAMMAS, col_total),
        "RCP": (RCP_RHOS, rcp_total),
    }
    if hg_total is not None:
        candidates["HG"] = (HG_LEVELS, hg_total)
    return {name: max(grid, key=evaluate) for name, (grid, evaluate) in candidates.items()}


def sampled_reward(samples, weights, matrix, gamma, *, col=False):
    seeds = samples.col_seeds if col else samples.sam_seeds
    return sum(policies.sample(p, weights, matrix, gamma, np.random.RandomState(seed),
                               col=col)
               for p, seed in zip(samples.paths, seeds))


def rcp_reward(samples, graph, flows, rho):
    labels = policies.label_distribution(graph, rho, flows=flows)
    return sum(policies.rcp(p, graph.weights, labels, np.random.RandomState(seed))
               for p, seed in zip(samples.paths, samples.rcp_seeds))


def hg_reward(samples, graph, levels):
    tree = policies.regions(graph.mapping, levels)
    return sum(policies.hierarchical(p, graph.weights, tree) for p in samples.paths)


def train_policies(graph, training, sam, col, flows, use_hg):
    weights = graph.weights
    batch = batch_solver(weights, training=True)
    return select(
        training,
        lambda b: sum(batch(p, b) for p in training.paths),
        lambda g: sampled_reward(training, weights, sam, g),
        lambda g: sampled_reward(training, weights, col, g, col=True),
        lambda rho: rcp_reward(training, graph, flows, rho),
        (lambda levels: hg_reward(training, graph, levels)) if use_hg else None,
    )


def evaluate(case, graph, gammas, settings, instance):
    """Yield one result per policy and gamma on a common test set."""
    sam, col = probabilities(graph)
    weights = graph.weights
    sweep = case.algorithms in (("SAM",), ("COL",))
    if not sweep:
        training = sample_set(graph, case, settings.horizon, settings.train_size,
                              instance, test=False)
        flows = rcp_flows(graph)
        chosen = train_policies(graph, training, sam, col, flows, "HG" in case.algorithms)

    test = sample_set(graph, case, settings.horizon, settings.test_size, instance, test=True)
    off = sum(matching(weights, p.types, p.durations) for p in test.paths)
    if off <= 0:
        raise ValueError(f"Zero offline reward for {case}. Increase --horizon or --test-size.")

    def result(name, reward, gamma=None, tuned=None):
        return dict(instance=instance + 1, algorithm=name, gamma=gamma, tuned=tuned,
                    reward=reward, off=off, ratio=reward / off)

    if sweep:
        name, = case.algorithms
        use_col = name == "COL"
        matrix = col if use_col else sam
        for gamma in gammas:
            reward = sampled_reward(test, weights, matrix, gamma, col=use_col)
            yield result(name, reward, gamma=gamma)
        return

    batch = batch_solver(weights)
    totals = {
        "GRD": sum(policies.greedy(p, weights) for p in test.paths),
        "BAT": sum(batch(p, chosen["BAT"]) for p in test.paths),
        "RCP": rcp_reward(test, graph, flows, chosen["RCP"]),
        "SAM+": sampled_reward(test, weights, sam, chosen["SAM+"]),
        "COL+": sampled_reward(test, weights, col, chosen["COL+"], col=True),
    }
    if "HG" in chosen:
        totals["HG"] = hg_reward(test, graph, chosen["HG"])
    for name in case.algorithms:
        yield result(name, totals[name], tuned=chosen.get(name))


def run_case(case, gammas, settings, data):
    """Keep graph generation and sample streams independent of worker scheduling."""
    rng = random.Random(1)
    rows = []
    for instance in range(settings.instances):
        graph = make_graph(case, rng, data)
        rows.extend(evaluate(case, graph, gammas, settings, instance))
    return rows
