"""Check instance generation, offline matching and online policies."""
import random
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fom.design import Settings, plan, points
from fom.experiment import run_case
from fom.model import Path as SamplePath
from fom.model import Graph, make_graph, sample_path
from fom.nyc import trip_counts, weights
from fom.optimization import batch_solver, matching
from fom.policies import label_distribution, rcp, regions


class DesignTests(unittest.TestCase):
    def test_poisson_mean_range_and_endpoints(self):
        # The paper sets two distinct types to 1 and D and samples all others on [1, D].
        for d in (2, 10, 20):
            case = next(p.case for p in points(3) if p.case.distribution == "poi" and p.x == d)
            draws = random.Random(1)
            graph = make_graph(case, draws)
            self.assertEqual(graph.means.min(), 1)
            self.assertEqual(graph.means.max(), d)
            self.assertEqual(np.count_nonzero(graph.means == 1), 1)
            self.assertEqual(np.count_nonzero(graph.means == d), 1)
            np.testing.assert_array_equal(graph.means, make_graph(case, random.Random(1)).means)

        case = next(p.case for p in points(3) if p.case.distribution == "poi")
        draws = Mock()
        draws.uniform.return_value = 1.5
        draws.sample.return_value = [3, 7]
        means = make_graph(case, draws).means
        self.assertTrue(draws.uniform.called)
        self.assertTrue(all(c.args == (1, case.d) for c in draws.uniform.call_args_list))
        self.assertEqual((means[3], means[7]), (1, case.d))

    def test_poisson_durations_remain_untruncated(self):
        case = next(p.case for p in points(3) if p.case.distribution == "poi" and p.x == 2)
        graph = make_graph(case, random.Random(1))
        path = sample_path(graph, case, 500, np.random.RandomState(0))
        self.assertIn(0, path.durations)
        self.assertGreater(max(path.durations), case.d)

    def test_geographic_filter(self):
        origins = [[-74, 41], [-74.1, 41.1], [0, 0]]
        destinations = [[-73.8, 40.7], [0, 0], [-73.9, 41.1]]
        self.assertEqual(trip_counts(origins, destinations).sum(), 2)

    def test_route_length_limit(self):
        # Solo distances of 4, with joint lengths 8 and 10 for trips 1 and 2.
        mapping = np.array([[0, 0, 4, 0], [0, 2, 4, 2], [0, 3, 4, 3]])
        matrix = weights(mapping, 1.5)
        self.assertEqual(matrix[0, 1], .5)
        self.assertEqual(matrix[0, 2], 0)
        np.testing.assert_array_equal(matrix, matrix.T)

    def test_route_constraint_for_all_trip_counts(self):
        for case in plan(9):
            grid = np.array([[0, 3 * (i % 2), 4, 3 * (i % 2)] for i in range(case.m)])
            data = {case.m: (np.full(case.m, 1 / case.m), grid)}
            graph = make_graph(case, random.Random(1), data)
            self.assertEqual(graph.weights[0, 1], 0)
            self.assertGreater(graph.weights[0, 0], 0)

    def test_paths_include_last_available_period(self):
        case = next(points(6)).case
        graph = make_graph(case, random.Random(1))
        self.assertTrue(np.all(graph.means == 5))
        path = sample_path(graph, case, 40, np.random.RandomState(0))
        for t, live in enumerate(path.candidates):
            self.assertTrue(4 <= path.durations[t] <= 6)
            self.assertEqual(live, tuple(i for i in range(t) if i + path.durations[i] >= t))


class PolicyTests(unittest.TestCase):
    def test_integral_off_and_batch(self):
        w = np.ones((1, 1))
        # A degree-only LP scores 1.5 on this triangle. A matching has one edge.
        self.assertAlmostEqual(matching(w, [0, 0, 0], [2, 1, 0]), 1)
        self.assertEqual(matching(w, [0, 0], [0, 0]), 0)
        self.assertEqual(matching(w, [0, 0], [1, 0]), 1)
        self.assertAlmostEqual(matching(w, [0, 0, 0]), 1)
        # First agent expires before the block closes. Last block is partial.
        path = SamplePath([0] * 5, [1, 0, 0, 1, 0], [])
        self.assertEqual(batch_solver(w)(path, 3), 1)

    def test_off_matches_exhaustive_search(self):
        rng = np.random.RandomState(4)
        for n in range(2, 10):
            w = rng.uniform(0, 3, (3, 3))
            w = w + w.T
            types = rng.randint(3, size=n)
            durations = rng.randint(0, 5, size=n)

            def optimum(available):
                if len(available) < 2:
                    return 0
                i, *rest = available
                best = optimum(rest)
                for j in rest:
                    if i + durations[i] >= j:
                        reward = w[types[i], types[j]]
                        best = max(best, reward + optimum([k for k in rest if k != j]))
                return best

            self.assertAlmostEqual(matching(w, types, durations), optimum(range(n)))

    def test_training_batches_match_integer_solver(self):
        rng = np.random.RandomState(17)
        for n in (3, 5, 9, 12, 13):
            w = rng.rand(5, 5)
            w += w.T
            w[w < .65] = 0
            path = SamplePath(rng.randint(0, 5, n).tolist(), [n]*n, [])
            self.assertAlmostEqual(batch_solver(w, training=True)(path, n),
                                   batch_solver(w)(path, n))

    def test_hg_tree_depth(self):
        coords = np.array([[0, 0, 4, 0], [4, 19, 7, 0], [19, 18, 5, 2]])
        deep = regions(coords, 6)
        for depth in range(2, 7):
            self.assertEqual(regions(coords, depth), [p[:depth] for p in deep])

    def test_rcp_matches_algorithm_2_backward_recursion(self):
        # An unequal-rate row with a nontrivial order and four positive flows.
        rates = np.array([.1, .3, .2, .4])
        graph = Graph(np.ones((4, 4)), rates, np.array([3., 1., 2., 4.]))
        flows = np.zeros((4, 4))
        flows[0] = [0.0006, 0.006, 0.000001, 0.005]
        flows[2, 1] = 0.002
        for rho in (0.05, .25, 1.0):
            passive, orders, cdfs = label_distribution(graph, rho, flows=flows)
            np.testing.assert_allclose(passive, .5)
            self.assertEqual(orders, [[1, 3, 0, 2], [], [1], []])
            self.assertEqual(cdfs[2], [1.0])
            self.assertEqual(cdfs[1], [])
            order = orders[0]
            mu = 1 / graph.means[0]
            demand = rates / 2
            denom = [mu + sum(demand[j] for j in order[:k + 1])
                     for k in range(len(order))]
            mass = np.zeros(len(order))
            for k in reversed(range(len(order))):
                j = order[k]
                rest = sum(demand[j] * mass[q] / denom[q] for q in range(k + 1, len(order)))
                mass[k] = denom[k] / demand[j] * (rho * flows[0, j] - rest)
            np.testing.assert_allclose(cdfs[0], np.cumsum(mass / mass.sum()))
            self.assertEqual(cdfs[0][-1], 1.0)

    def test_rcp_conditional_labels_and_ties(self):
        graph = Graph(np.ones((3, 3)), np.array([.5, .25, .25]), np.full(3, 2))
        flows = np.array([[0., .01, .01], [0., 0., 0.], [0., 0., 0.]])
        low = label_distribution(graph, .05, flows=flows)
        high = label_distribution(graph, 1, flows=flows)
        self.assertEqual(low[1], [[1, 2], [], []])
        self.assertEqual(low[2], [[0., 1.], [], []])
        self.assertEqual(low[2], high[2])
        # The first label has zero probability, even if the uniform draw is zero.
        path = SamplePath([0, 2], [1, 0], [(), (0,)])
        rng = Mock()
        rng.random_sample.side_effect = [.8, 0., .2]
        self.assertEqual(rcp(path, graph.weights, low, rng), 1)

    def test_rcp_labels_use_the_whole_prefix(self):
        labels = ([.5]*3, [[1, 2], [], []], [[.4, 1.], [], []])
        for draw, partner, reward in ((.1, 1, 1), (.1, 2, 0), (.9, 2, 1), (.9, 1, 1)):
            path = SamplePath([0, partner], [1, 0], [(), (0,)])
            rng = Mock()
            rng.random_sample.side_effect = [.8, draw, .1]
            self.assertEqual(rcp(path, np.ones((3, 3)), labels, rng), reward)

    def test_rcp_passive_matches_best_available_only_once(self):
        # Two active agents and an empty-support agent arrive before two passive ones.
        labels = ([.5]*4, [[2], [2], [], []], [[1.], [1.], [], []])
        path = SamplePath([0, 1, 3, 2, 2], [3, 3, 2, 1, 0],
                          [(), (0,), (0, 1), (0, 1, 2), (1, 2, 3)])
        weights = np.ones((4, 4))
        weights[2, 1] = weights[1, 2] = 3
        rng = Mock()
        rng.random_sample.side_effect = [.8, .2, .8, .2, .8, .2, .1, .1]
        self.assertEqual(rcp(path, weights, labels, rng), 3)

    def test_repeatable_ratios_and_tuning(self):
        case = next(points(3)).case
        settings = Settings(horizon=50, instances=2, train_size=2, test_size=2)
        result = run_case(case, (1,), settings, None)
        self.assertEqual(result, run_case(case, (1,), settings, None))
        self.assertEqual({r["algorithm"] for r in result}, set(case.algorithms))
        self.assertEqual({r["instance"] for r in result}, {1, 2})
        for row in result:
            self.assertEqual(row["ratio"], row["reward"] / row["off"])
            self.assertTrue(0 <= row["ratio"] <= 1 + 1e-8)


if __name__ == "__main__":
    unittest.main()
