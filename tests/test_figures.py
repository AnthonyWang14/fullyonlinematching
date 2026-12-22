"""Single-figure command, parameter grids, and plotted values."""
import csv
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "script"))
sys.path.insert(0, str(ROOT / "src"))

from run import main, options
from fom.design import FIGURES, GAMMA_FIGURES, plan, points, series_name
from fom.plotting import curves


class FigureTests(unittest.TestCase):
    def test_exactly_one_figure(self):
        for args in ([], ["--figure", "0"], ["--figure", "15"], ["--figure", "1", "2"],
                     ["--figure", "2", "--figure", "3"], ["--figure", "7", "--train-size", "0"]):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                options(args)
        args = options(["--figure", "7"])
        self.assertEqual((args.horizon, args.instances, args.train_size, args.test_size),
                         (500, 10, 20, 20))
        self.assertFalse(args.csv)
        self.assertEqual(args.format, "pdf")

    def test_parameter_grids(self):
        self.assertEqual([len(plan(n)) for n in FIGURES],
                         [12, 12, 30, 30, 60, 15, 30, 18, 15, 12, 12, 12, 15, 15])
        self.assertEqual({p.case.sigma for p in points(3)}, {5})
        self.assertEqual({p.case.d for p in points(6)}, {5})
        self.assertEqual({p.case.delta for p in points(6)}, set(range(1, 6)))
        self.assertEqual({p.case.algorithms for p in points(10)}, {("COL",)})
        self.assertEqual({p.case.rmin for p in points(12)}, {0, .3, .6, .9})
        self.assertEqual({p.case.factor for p in points(13)}, {1.1, 1.2, 1.3, 1.4, 1.5})
        self.assertEqual({p.case.m for p in points(14)}, {10, 15, 20, 25, 30})

    def test_three_panels_and_complete_observations(self):
        for n in FIGURES:
            with self.subTest(figure=n):
                rows = [dict(panel=p.panel, series=series_name(n, p.case, name), x=p.x,
                             instances=2, instance=i, ratio=.4 * i)
                        for p in points(n) for name in p.case.algorithms for i in (1, 2)]
                data = list(curves(n, rows))
                self.assertEqual({panel for panel, *_ in data}, {f"{n}{c}" for c in "abc"})
                for _, _, xs, ys in data:
                    np.testing.assert_allclose(ys, np.full(len(xs), .6))
                with self.assertRaises(ValueError):
                    list(curves(n, rows[:-1]))
                with self.assertRaises(ValueError):
                    list(curves(n, rows + rows[:1]))

    def test_display_smoothing_only_for_policy_comparisons(self):
        for n in FIGURES:
            first_x = next(points(n)).x
            rows = [dict(panel=p.panel, series=series_name(n, p.case, name), x=p.x,
                         instances=1, instance=1, ratio=float(p.x == first_x))
                    for p in points(n) for name in p.case.algorithms]
            _, _, _, ys = next(curves(n, rows))
            self.assertEqual(ys[0] == 1, n in GAMMA_FIGURES)

    def test_run_and_optional_csv(self):
        for n, extra in [(1, []), (9, ["--csv", "--format", "png"])]:
            with self.subTest(figure=n), TemporaryDirectory() as temp, redirect_stdout(io.StringIO()):
                main(["--figure", str(n), "--horizon", "60", "--train-size", "2",
                      "--test-size", "2", "--instances", "1", "--output", temp, *extra])
                folder = Path(temp) / f"figure-{n}"
                extension = "png" if extra else "pdf"
                expected = {f"figure-{n}{c}.{extension}" for c in "abc"}
                if extra:
                    expected.add("results.csv")
                    with (folder / "results.csv").open() as stream:
                        records = list(csv.DictReader(stream))
                    self.assertEqual(len(records), 15 * 6)
                    self.assertEqual({r["m"] for r in records}, {"10", "15", "20", "25", "30"})
                    for r in records:
                        self.assertAlmostEqual(float(r["ratio"]), float(r["reward"]) / float(r["off"]))
                self.assertEqual({p.name for p in folder.iterdir()}, expected)
                self.assertTrue(all(p.stat().st_size > 0 for p in folder.iterdir()))


if __name__ == "__main__":
    unittest.main()
