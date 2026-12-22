"""Online policies. Ties between agents of the same type favor earlier arrivals."""
from bisect import bisect_right
from collections import Counter

import numpy as np

from .model import EPS
from .nyc import GRID
from .optimization import rcp_flows


def greedy(path, weights):
    matched = set()
    total = 0.0
    for t, v in enumerate(path.types):
        best, value = None, EPS
        for i in path.candidates[t]:
            w = weights[path.types[i], v]
            if i not in matched and w > value:
                best, value = i, w
        if best is not None:
            matched.update((best, t))
            total += value
    return total


def sample(path, weights, probabilities, gamma, rng, *, col=False):
    """SAM shuffles agents, COL shuffles distinct types."""
    matched = [False] * len(path.types)
    total = 0.0
    for t, v in enumerate(path.types):
        candidates = [i for i in path.candidates[t] if not matched[i]
                      and (col or weights[path.types[i], v] > EPS)]
        types = [path.types[i] for i in candidates]
        if col:
            types = list(set(types))
        rng.shuffle(types)
        for u in types:
            if rng.random_sample() <= gamma * probabilities[u, v]:
                i = next(i for i in candidates if path.types[i] == u)
                matched[i] = matched[t] = True
                total += weights[u, v]
                break
    return total


def label_distribution(graph, rho, *, flows=None):
    """Algorithm 2, Appendix D.1. Return P(label=0), compatibility orders and
    conditional CDFs on labels 1,...,|S_i|. 'flows' is the unscaled RB optimum.
    """
    if not 0 < rho <= 1:
        raise ValueError("RCP requires 0 < rho <= 1")
    if flows is None:
        flows = rcp_flows(graph)
    # lambda^p_i = (p_i / 2 - incoming_i) + incoming_i, with lambda_i = p_i.
    passive = graph.rates / 2
    orders, thresholds = [], []
    for i, duration in enumerate(graph.means):
        # A positive rho preserves both the support and the ordering.
        positive = np.flatnonzero(flows[i] > 0)
        if not len(positive):
            orders.append([])
            thresholds.append([])
            continue
        ratios = flows[i, positive] / passive[positive]
        permutation = np.argsort(-ratios, kind="stable")
        order = positive[permutation]
        ratios = ratios[permutation]
        # Let d_l = mu_i + sum_{j in S_i^l} lambda_j^p and
        # r_l = x*_{i,sigma(l)} / lambda^p_{sigma(l)}. Algorithm 2 gives
        # sum_{q >= l} hat_lambda_{i,q} / d_q = rho * r_l. Subtract the
        # next suffix to evaluate its backward recursion in linear time.
        denom = 1.0 / duration + np.cumsum(passive[order])
        mass = rho * denom * (ratios - np.r_[ratios[1:], 0.0])
        cdf = np.cumsum(mass)
        cdf /= cdf[-1]
        orders.append(order.tolist())
        thresholds.append(cdf.tolist())
    return passive / graph.rates, orders, thresholds


def rcp(path, weights, labels, rng):
    """Only a passive arrival matches, choosing the heaviest compatible live agent."""
    passive_prob, orders, thresholds = labels
    compatible = [()] * len(path.types)
    total = 0.0
    for t, v in enumerate(path.types):
        if rng.random_sample() >= passive_prob[v]:
            # The conditional law is one-based. A type with empty support has
            # no compatible partner on the active branch. Keep its draw in sync.
            draw = rng.random_sample()
            if orders[v]:
                label = bisect_right(thresholds[v], draw) + 1
                compatible[t] = orders[v][:label]
            continue
        best, value = None, -1.0
        for i in path.candidates[t]:
            if v in compatible[i]:
                weight = weights[v, path.types[i]]
                if weight > value:
                    best, value = i, weight
        if best is not None:
            compatible[best] = ()
            total += value
    return total


def regions(mapping, levels):
    """Return the HG path for each NYC type, counting the root as level one."""
    low, high = np.zeros_like(mapping), np.full_like(mapping, GRID)
    nodes = [np.zeros(len(mapping), dtype=int)]
    for _ in range(levels - 1):
        mid = (low + high) // 2
        upper = mapping >= mid
        branch = upper @ np.array([8, 4, 2, 1])
        nodes.append(16 * nodes[-1] + branch + 1)
        low = np.where(upper, mid, low)
        high = np.where(upper, high, mid)
    return np.column_stack(nodes).tolist()


def hierarchical(path, weights, tree):
    matched = set()
    total = 0.0
    for t in range(20, len(path.types), 2):
        v = path.types[t]
        live = [i for i in path.candidates[t] if i not in matched]
        if not live:
            continue
        counts = Counter(node for i in live for node in tree[path.types[i]])
        depth = max(k for k, node in enumerate(tree[v]) if counts[node])
        node = tree[v][depth]
        for _ in range(depth, len(tree[v]) - 1):
            children = range(16 * node + 1, 16 * node + 17)
            node = max(children, key=counts.__getitem__)
        i = next(i for i in live if tree[path.types[i]][-1] == node)
        matched.update((i, t))
        total += weights[path.types[i], v]
    return total
