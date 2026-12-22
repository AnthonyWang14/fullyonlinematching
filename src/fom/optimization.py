"""Optimization problems for OFF, BAT, SAM/COL and RCP."""
from functools import lru_cache

import gurobipy as gp
import numpy as np
from gurobipy import GRB

from .model import EPS


def solve(model):
    model.Params.OutputFlag = 0
    model.Params.Threads = 1
    model.optimize()
    if model.Status != GRB.OPTIMAL:
        raise RuntimeError(f"{model.ModelName} optimization status {model.Status}")


def matching(weights, types, durations=None):
    """Integer max-weight matching on overlapping arrivals or one live BAT block."""
    n = len(types)
    batch = durations is None
    threshold = EPS if batch else 0.0
    edge_weights = {}
    incidence = [[] for _ in types]
    for i, u in enumerate(types):
        stop = n if batch else min(n, i + durations[i] + 1)
        for j in range(i + 1, stop):
            w = weights[u, types[j]]
            if w > threshold:
                edge_weights[i, j] = w
                incidence[i].append((i, j))
                incidence[j].append((i, j))
    if not edge_weights:
        return 0.0
    with gp.Model("BAT" if batch else "OFF") as model:
        if not batch:
            model.Params.OutputFlag = 0
            model.Params.MIPGap = 0
            model.Params.MIPGapAbs = 0
        edges = model.addVars(list(edge_weights), ub=1, obj=edge_weights, vtype=GRB.BINARY)
        model.ModelSense = GRB.MAXIMIZE
        for incident in incidence:
            model.addConstr(gp.quicksum(edges[e] for e in incident) <= 1)
        solve(model)
        return model.ObjVal


def batch_solver(weights, *, training=False):
    """Cache per graph. Use exact subset recursion for small training blocks."""
    @lru_cache(maxsize=16384)
    def optimum(types):
        if len(types) < 2:
            return 0.0
        if len(types) == 2:
            w = weights[types[0], types[1]]
            return w if w > EPS else 0.0
        if training and len(types) <= 12:
            # Either the first vertex is unmatched, or its partner is one of the rest.
            u, rest = types[0], types[1:]
            best = optimum(rest)
            for j, v in enumerate(rest):
                w = weights[u, v]
                if w > EPS:
                    best = max(best, w + optimum(rest[:j] + rest[j+1:]))
            return best
        return matching(weights, types)

    def reward(path, size):
        total = 0.0
        for start in range(0, len(path.types), size):
            end = min(start + size, len(path.types))
            live = tuple(path.types[i] for i in range(start, end)
                         if i + path.durations[i] >= end - 1)
            total += optimum(tuple(sorted(live)) if training else live)
        return total

    return reward


def probabilities(graph):
    """Solve the common LP once and return SAM and COL acceptance matrices."""
    rates, means = graph.rates, graph.means
    ids = range(len(rates))
    with gp.Model("SAM") as model:
        x = model.addVars(ids, ids)
        model.setObjective(gp.quicksum(graph.weights[i, j] * rates[j] * x[i, j]
                                       for i in ids for j in ids), GRB.MAXIMIZE)
        for i in ids:
            incoming = gp.quicksum(x[j, i] * rates[i] for j in ids)
            outgoing = gp.quicksum(x[i, j] * rates[j] for j in ids)
            model.addConstr(incoming + outgoing <= rates[i])
        for i in ids:
            for j in ids:
                model.addConstr(x[i, j] <= rates[i] * means[i])
        solve(model)
        raw = np.array([[x[i, j].X for j in ids] for i in ids])

    # Types with zero expected stay are never available as a previous arrival.
    mass = rates * means
    scale = np.divide(1., mass, out=np.zeros_like(mass), where=mass > 0)
    col = raw * np.maximum(1., scale[:, None])
    flow = raw * rates
    duration = np.add.outer(means, means)
    joint = np.divide(flow + flow.T, duration, out=np.zeros_like(raw), where=duration >= EPS)
    adjusted = joint * means[:, None] / rates
    sam = np.divide(adjusted, mass[:, None], out=np.zeros_like(raw),
                    where=means[:, None] >= EPS)
    return sam, col


def rcp_flows(graph):
    rates, means = graph.rates, graph.means
    ids = range(len(rates))
    with gp.Model("RCP") as model:
        unmatched = model.addVars(ids)
        x = model.addVars(ids, ids)
        model.setObjective(gp.quicksum(graph.weights[i, j] * x[i, j]
                                       for i in ids for j in ids), GRB.MAXIMIZE)
        for i in ids:
            flow = gp.quicksum(x[i, j] + x[j, i] for j in ids)
            model.addConstr(unmatched[i] + flow == rates[i])
        for i in ids:
            for j in ids:
                model.addConstr(x[i, j] <= rates[j] * unmatched[i] * means[i])
        solve(model)
        return np.array([[x[i, j].X for j in ids] for i in ids])
