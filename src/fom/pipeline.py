"""Run all cases for a single figure in deterministic output order."""
import csv
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict

from . import nyc
from .design import plan, points, series_name
from .experiment import run_case


def simulate(figure, settings, jobs, data_path):
    tasks = plan(figure)
    data = nyc.prepare(data_path) if any(c.factor is not None for c in tasks) else None
    results = {}

    def record(case, rows):
        results[case] = rows
        print(f"Figure {figure} | {len(results)}/{len(tasks)} cases", flush=True)

    if jobs == 1:
        for case, gammas in tasks.items():
            record(case, run_case(case, gammas, settings, data))
    else:
        with ProcessPoolExecutor(max_workers=min(jobs, len(tasks))) as pool:
            futures = {pool.submit(run_case, case, gammas, settings, data): case
                       for case, gammas in tasks.items()}
            for future in as_completed(futures):
                record(futures[future], future.result())

    return list(instance_rows(figure, settings, results))


def instance_rows(figure, settings, results):
    """Attach the experimental parameters to each held-out observation."""
    for point in points(figure):
        c = point.case
        synthetic = c.factor is None
        delta = (c.delta or 1) if c.distribution == "uni" else None
        for row in results[c]:
            if row["gamma"] is not None and row["gamma"] != point.gamma:
                continue
            yield dict(panel=point.panel, x=point.x, series=series_name(figure, c, row["algorithm"]),
                       distribution=c.distribution, D=c.d, delta=delta, m=c.m, A=c.factor,
                       sigma=c.sigma if synthetic else None, rmin=c.rmin if synthetic else None,
                       **asdict(settings), **row)


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
