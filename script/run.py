#!/usr/bin/env python3
"""Run one fully online matching experiment and plot its three panels."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fom.design import FIGURES, GAMMA_FIGURES, Settings


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def options(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("--figure", required=True, type=int, action="append", choices=FIGURES,
                        default=argparse.SUPPRESS,
                        help="figure number in the paper")
    parser.add_argument("--horizon", type=positive, default=Settings.horizon,
                        help="arrivals per path")
    parser.add_argument("--instances", type=positive, default=Settings.instances,
                        help="instances per parameter setting")
    parser.add_argument("--train-size", type=positive, default=Settings.train_size,
                        help="tuning paths per instance for Figures 3–9")
    parser.add_argument("--test-size", type=positive, default=Settings.test_size,
                        help="test paths per instance")
    parser.add_argument("--jobs", type=positive, default=1, help="parallel workers")
    parser.add_argument("--format", choices=("pdf", "png"), default="pdf",
                        help="file type for each panel")
    parser.add_argument("--csv", action="store_true", help="also save per-instance test results")
    parser.add_argument("--output", type=Path, default=ROOT / "output",
                        help="parent of the figure directory")
    args = parser.parse_args(argv)
    if len(args.figure) != 1:
        parser.error("select exactly one --figure")
    args.figure = args.figure[0]
    if args.horizon < 2:
        parser.error("--horizon must be at least 2")
    return args


def main(argv=None):
    args = options(argv)
    from fom.pipeline import simulate, write_csv
    from fom.plotting import plot

    settings = Settings(horizon=args.horizon, instances=args.instances,
                        train_size=0 if args.figure in GAMMA_FIGURES else args.train_size,
                        test_size=args.test_size)
    folder = args.output / f"figure-{args.figure}"
    rows = simulate(args.figure, settings, args.jobs, ROOT / "data" / "nyc_trips.npz")
    folder.mkdir(parents=True, exist_ok=True)
    plot(args.figure, rows, folder, args.format)
    if args.csv:
        write_csv(folder / "results.csv", rows)
    print(f"Saved Figure {args.figure} (a, b, c) in {folder.resolve()}")


if __name__ == "__main__":
    main()
