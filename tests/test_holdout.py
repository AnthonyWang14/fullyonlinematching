"""Checks for the held-out evaluation protocol."""
import random
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fom.design import Settings, points
from fom.experiment import run_case, sample_set, select
from fom.model import make_graph


class HoldoutTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(instances=1, horizon=40, train_size=3, test_size=2)
        self.point = next(points(3))
        self.case = self.point.case

    def test_independent_reproducible_splits(self):
        case = next(points(6)).case
        graph = make_graph(case, random.Random(1))
        seen = set()
        for instance in (0, 1):
            for test in (False, True):
                args = (graph, case, 40, 20, instance)
                sample = sample_set(*args, test=test)
                repeat = sample_set(*args, test=test)
                self.assertEqual(sample.paths, repeat.paths)
                for policy in ("sam_seeds", "col_seeds", "rcp_seeds"):
                    np.testing.assert_array_equal(getattr(sample, policy), getattr(repeat, policy))
                for path in sample.paths:
                    key = tuple(path.types), tuple(path.durations)
                    self.assertNotIn(key, seen)
                    seen.add(key)
        self.assertEqual(len(seen), 80)

    def test_tuning_uses_training_only(self):
        with patch("fom.experiment.select", wraps=select) as choose:
            test = run_case(self.case, (1,), self.settings, None)
            choose.assert_called_once()
            self.assertEqual(len(choose.call_args.args[0].paths), self.settings.train_size)
        other = run_case(self.case, (1,), replace(self.settings, test_size=5), None)
        self.assertNotEqual(test, other)
        tuned = {r["algorithm"]: r["tuned"] for r in test}
        self.assertEqual(tuned, {r["algorithm"]: r["tuned"] for r in other})
        self.assertEqual(tuned["RCP"], .05)
        self.assertIsNone(tuned["GRD"])

    def test_batch_limit_and_ties(self):
        graph = make_graph(self.case, random.Random(1))
        training = sample_set(graph, self.case, 40, 20, 0, test=False)
        for duration in (0, 4, 35):
            for path in training.paths:
                path.durations = [duration] * 40
            params = select(training, lambda b: b, lambda g: 1, lambda g: g,
                            lambda r: -abs(r - .65), lambda h: -abs(h - 5))
            self.assertEqual(params, {"BAT": max(1, duration), "SAM+": 1, "COL+": 10,
                                      "RCP": .65, "HG": 5})
        tied = select(training, *(lambda _: 0 for _ in range(5)))
        self.assertEqual(tied, {"BAT": 1, "RCP": .05, "HG": 2, "SAM+": 1, "COL+": 1})

    def test_gamma_sweep_has_no_tuning(self):
        case = next(points(1)).case
        with patch("fom.experiment.select", side_effect=AssertionError("unexpected tuning")):
            rows = run_case(case, (0.1, 1, 10), self.settings, None)
        self.assertEqual([r["gamma"] for r in rows], [0.1, 1, 10])
        self.assertTrue(all(r["tuned"] is None for r in rows))
        self.assertEqual(len({r["off"] for r in rows}), 1)
        self.assertEqual(rows[1], run_case(case, (1,), self.settings, None)[0])


if __name__ == "__main__":
    unittest.main()
