"""Parameter grids for Figures 1–14."""
from dataclasses import dataclass
from typing import Optional

DISTRIBUTIONS = ("geo", "uni", "poi")
GAMMA_SIGMAS = (0.5, 1, 3, 5)
D_VALUES = tuple(range(2, 21, 2))
A_VALUES = tuple(i / 10 for i in range(10, 16))
TYPE_COUNTS = (10, 15, 20, 25, 30)
FIGURES = tuple(range(1, 15))
GAMMA_FIGURES = (1, 2, 10, 11, 12, 13, 14)
GAMMA_RMINS = (0, .3, .6, .9)
# Paper Section 6.2. Preserve ascending order so a tie selects the smallest value.
RCP_RHOS = tuple(i / 20 for i in range(1, 21))
HG_LEVELS = tuple(range(2, 7))
TUNING_GAMMAS = tuple(range(1, 11))


def batch_sizes(paths):
    """Use observed durations from the tuning split, including any values above 20."""
    largest = max(max(path.durations) for path in paths)
    return range(1, max(1, largest) + 1)


SYN = ("RCP", "GRD", "BAT", "SAM+", "COL+")
NYC = ("GRD", "HG", "BAT", "RCP", "SAM+", "COL+")


@dataclass(frozen=True)
class Settings:
    horizon: int = 500
    instances: int = 10
    train_size: int = 20
    test_size: int = 20


@dataclass(frozen=True)
class Case:
    distribution: str
    d: int = 10
    sigma: float = 5
    rmin: float = 0
    m: int = 20
    factor: Optional[float] = None   # NYC only
    delta: Optional[int] = None      # Figure 6, uniform with mean 5
    algorithms: tuple = SYN


@dataclass(frozen=True)
class Point:
    panel: str
    x: float
    case: Case
    gamma: float = 1


def points(figure):
    """One point per x and instance specification, before splitting by policy."""
    if figure not in FIGURES:
        raise ValueError(f"Unknown figure {figure}")
    for i, dist in enumerate(DISTRIBUTIONS):
        panel = str(figure) + "abc"[i]
        if figure in GAMMA_FIGURES:
            algorithm = "COL" if figure in (10, 11) else "SAM"
            if figure == 12:
                cases = [Case(dist, rmin=r, algorithms=("SAM",)) for r in GAMMA_RMINS]
            elif figure == 13:
                cases = [Case(dist, factor=a, algorithms=("SAM",)) for a in A_VALUES[1:]]
            elif figure == 14:
                cases = [Case(dist, m=m, factor=1.3, algorithms=("SAM",)) for m in TYPE_COUNTS]
            else:
                cases = [Case(dist, sigma=s, algorithms=(algorithm,)) for s in GAMMA_SIGMAS]
            for k in range(1, 11):
                gamma = k / 10 if figure in (1, 10) else k
                for case in cases:
                    yield Point(panel, gamma, case, gamma)
        elif figure == 3:
            for d in D_VALUES:
                yield Point(panel, d, Case(dist, d=d, sigma=5))
        elif figure == 4:
            for k in range(10):
                yield Point(panel, k / 10, Case(dist, rmin=k / 10))
        elif figure == 5:
            for k in range(1, 21):
                yield Point(panel, k / 4, Case(dist, sigma=k / 4))
        elif figure == 6:
            for delta in range(1, 6):
                case = Case("uni", d=5, sigma=(1, 3, 5)[i], delta=delta)
                yield Point(panel, delta, case)
        elif figure == 7:
            for d in D_VALUES:
                yield Point(panel, d, Case(dist, d=d, factor=1.3, algorithms=NYC))
        elif figure == 8:
            for a in A_VALUES:
                yield Point(panel, a, Case(dist, factor=a, algorithms=NYC))
        else:
            for m in TYPE_COUNTS:
                yield Point(panel, m, Case(dist, m=m, factor=1.3, algorithms=NYC))


def plan(figure):
    """Evaluate each gamma on the same paths for a given case."""
    tasks = {}
    for point in points(figure):
        tasks.setdefault(point.case, set()).add(point.gamma)
    return {case: tuple(sorted(gammas)) for case, gammas in tasks.items()}


def series_name(figure, case, name):
    if figure == 12:
        return f"l_m={case.rmin:g}"
    if figure == 13:
        return f"A={case.factor:g}"
    if figure == 14:
        return f"m={case.m}"
    if figure in GAMMA_FIGURES:
        return f"sigma={case.sigma:g}"
    return name
